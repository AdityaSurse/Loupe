"""Command-line interface for Loupe."""

from __future__ import annotations

import asyncio
import ctypes.util
import json
import shutil
import subprocess
import sys
import urllib.error
import urllib.request
from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum
from pathlib import Path

import typer
from rich.live import Live
from rich.panel import Panel
from rich.table import Table
from rich.text import Text

from loupe import __version__
from loupe.brain import Agent, RecentContext, create_provider, resolve_reference
from loupe.config import load_settings
from loupe.ears import (
    MicStream,
    SpeechToText,
    UtteranceRecorder,
    VoiceActivityDetector,
    WakeWordDetector,
    create_stt_backend,
    frame_dbfs,
)
from loupe.errors import friendly_error_message
from loupe.events import Event, EventBus, EventType
from loupe.log import configure_logging, console
from loupe.memory import (
    MemoryStore,
    append_project_note,
    is_continue_session_phrase,
    is_yesterday_summary_phrase,
    load_project_notes,
    parse_remember_command,
)
from loupe.metrics import LatencyTracker
from loupe.mouth import Speaker, create_tts_backend
from loupe.server import DEFAULT_SERVER_PORT, SERVER_HOST, create_app, serve_app
from loupe.session import Session, SessionState, echo_brain
from loupe.setup_wizard import run_setup
from loupe.tools import (
    ConfirmationGate,
    DictationSession,
    ToolRegistry,
    WorkspaceGuard,
    is_redo_phrase,
    is_start_dictating_phrase,
    is_stop_dictating_phrase,
    is_undo_phrase,
    parse_open_project_command,
    register_core_tools,
    resolve_project_path,
)
from loupe.tools.office import (
    is_open_it_phrase,
    open_output_file,
    register_office_tools,
)

app = typer.Typer(
    name="loupe",
    help="Loupe — a voice-first, dual-mode AI agent (typing + voice).",
    no_args_is_help=False,
)


def _launch_interactive(
    *,
    mode: str,
    web: bool,
    cwd: Path,
) -> None:
    """Entry hook for the interactive ``loupe>`` REPL (implemented in Phase 20)."""
    console.print(
        f"[bold violet]Loupe v{__version__}[/bold violet] — "
        f"mode=[bold]{mode}[/bold], cwd=[cyan]{cwd}[/cyan], web={web}"
    )
    console.print(
        "[dim]Interactive REPL launches here (Phase 20). "
        "Run [bold]loupe run[/bold] for the active voice loop or "
        "[bold]loupe --help[/bold] for all commands.[/dim]"
    )


def _version_callback(value: bool) -> None:
    if value:
        console.print(f"loupe-agent {__version__}")
        raise typer.Exit()


@app.callback(invoke_without_command=True)
def root(
    ctx: typer.Context,
    voice: bool = typer.Option(False, "--voice", help="Start interactive session in voice mode."),
    typing: bool = typer.Option(False, "--type", help="Start interactive session in typing mode."),
    web: bool = typer.Option(
        False,
        "--web",
        help="Start and open the local browser UI at http://127.0.0.1:7420.",
    ),
    cwd: str | None = typer.Option(
        None,
        "--cwd",
        metavar="PATH",
        help="Working directory / workspace root for the session.",
    ),
    show_version: bool = typer.Option(
        False,
        "--version",
        callback=_version_callback,
        is_eager=True,
        help="Print the Loupe version and exit.",
    ),
) -> None:
    """Open the interactive Loupe session when invoked with no subcommand."""
    _ = show_version
    if ctx.invoked_subcommand is not None:
        return
    if voice and typing:
        console.print("[bold red]Choose either --voice or --type, not both.[/bold red]")
        raise typer.Exit(code=2)
    mode = "voice" if voice else "typing"
    target_dir = Path(cwd).expanduser().resolve() if cwd else Path.cwd()
    _launch_interactive(mode=mode, web=web, cwd=target_dir)


class CheckStatus(StrEnum):
    """Outcome of a single ``loupe doctor`` diagnostic check."""

    PASS = "PASS"
    WARN = "WARN"
    FAIL = "FAIL"


@dataclass(frozen=True, slots=True)
class CheckResult:
    """Result row displayed by ``loupe doctor``."""

    name: str
    status: CheckStatus
    details: str


_STATUS_STYLES: dict[CheckStatus, str] = {
    CheckStatus.PASS: "bold green",
    CheckStatus.WARN: "bold yellow",
    CheckStatus.FAIL: "bold red",
}


def _check_python() -> CheckResult:
    version = f"{sys.version_info.major}.{sys.version_info.minor}.{sys.version_info.micro}"
    if (sys.version_info.major, sys.version_info.minor) >= (3, 11):
        return CheckResult("Python >= 3.11", CheckStatus.PASS, version)
    return CheckResult("Python >= 3.11", CheckStatus.FAIL, f"{version} (requires >= 3.11)")


def _check_ffmpeg() -> CheckResult:
    ffmpeg_path = shutil.which("ffmpeg")
    if not ffmpeg_path:
        return CheckResult("ffmpeg", CheckStatus.FAIL, "Not found on PATH (brew install ffmpeg)")
    try:
        proc = subprocess.run(
            [ffmpeg_path, "-version"],
            capture_output=True,
            text=True,
            timeout=3,
            check=False,
        )
        first_line = proc.stdout.splitlines()[0] if proc.stdout else ffmpeg_path
        return CheckResult("ffmpeg", CheckStatus.PASS, first_line)
    except (OSError, subprocess.SubprocessError):
        return CheckResult("ffmpeg", CheckStatus.PASS, ffmpeg_path)


def _check_portaudio() -> CheckResult:
    lib = ctypes.util.find_library("portaudio")
    if lib:
        return CheckResult("PortAudio", CheckStatus.PASS, lib)

    for candidate in (
        Path("/opt/homebrew/lib/libportaudio.dylib"),
        Path("/usr/local/lib/libportaudio.dylib"),
    ):
        if candidate.is_file():
            return CheckResult("PortAudio", CheckStatus.PASS, str(candidate))

    return CheckResult("PortAudio", CheckStatus.FAIL, "Not found (brew install portaudio)")


def _check_mic_access() -> CheckResult:
    try:
        import sounddevice as sd  # type: ignore[import-not-found]
    except ImportError:
        return CheckResult(
            "Microphone",
            CheckStatus.WARN,
            "sounddevice not installed yet (audio I/O arrives in a later phase)",
        )

    try:
        devices = sd.query_devices()
        inputs = [dev for dev in devices if dev.get("max_input_channels", 0) > 0]
        if not inputs:
            return CheckResult("Microphone", CheckStatus.FAIL, "No input devices detected")
        default_in = sd.default.device[0] if isinstance(sd.default.device, (list, tuple)) else None
        name = inputs[0]["name"]
        if isinstance(default_in, int) and 0 <= default_in < len(devices):
            name = devices[default_in]["name"]
        return CheckResult(
            "Microphone",
            CheckStatus.PASS,
            f"{len(inputs)} input(s); default: {name}",
        )
    except Exception as exc:
        return CheckResult("Microphone", CheckStatus.FAIL, f"Mic query failed: {exc}")


def _check_ollama(ollama_host: str) -> CheckResult:
    url = f"{ollama_host.rstrip('/')}/api/tags"
    request = urllib.request.Request(url, method="GET")
    try:
        with urllib.request.urlopen(request, timeout=2.0) as response:
            payload = json.loads(response.read().decode("utf-8"))
            models = payload.get("models", [])
            return CheckResult(
                "Ollama",
                CheckStatus.PASS,
                f"Running at {ollama_host} ({len(models)} model(s) loaded)",
            )
    except (urllib.error.URLError, TimeoutError, OSError, json.JSONDecodeError) as exc:
        return CheckResult("Ollama", CheckStatus.FAIL, f"Unreachable at {ollama_host} ({exc})")


def run_doctor(ollama_host: str) -> list[CheckResult]:
    """Run all environment checks and return their structured results."""
    return [
        _check_python(),
        _check_ffmpeg(),
        _check_portaudio(),
        _check_mic_access(),
        _check_ollama(ollama_host),
    ]


@app.command()
def doctor() -> None:
    """Check local dependencies, audio access, and Ollama availability."""
    settings = load_settings()
    configure_logging(settings.log_level)

    results = run_doctor(settings.ollama_host)

    table = Table(title=f"Loupe Doctor (v{__version__})", show_lines=False)
    table.add_column("Check", style="bold cyan", no_wrap=True)
    table.add_column("Status", justify="center", no_wrap=True)
    table.add_column("Details")

    for result in results:
        style = _STATUS_STYLES[result.status]
        table.add_row(result.name, f"[{style}]{result.status}[/{style}]", result.details)

    console.print(table)

    if any(result.status == CheckStatus.FAIL for result in results):
        raise typer.Exit(code=1)


def _render_level_meter(dbfs: float, prob: float, *, speaking: bool, utterances: int) -> Text:
    width = 28
    ratio = max(0.0, min(1.0, (dbfs + 60.0) / 60.0))
    filled = round(ratio * width)
    if dbfs > -10.0:
        bar_style = "bold red"
    elif dbfs > -24.0:
        bar_style = "bold yellow"
    else:
        bar_style = "bold green"

    state_label = "SPEAKING" if speaking else "IDLE    "
    state_style = "bold magenta" if speaking else "dim cyan"

    meter = Text()
    meter.append(f"[{state_label}] ", style=state_style)
    meter.append("[", style="dim")
    meter.append("█" * filled, style=bar_style)
    meter.append("░" * (width - filled), style="dim")
    meter.append("] ", style="dim")
    meter.append(f"{dbfs:5.1f} dBFS", style="bold white")
    meter.append(f"  vad={prob:0.2f}", style="cyan")
    meter.append(f"  utterances={utterances}", style="dim")
    return meter


async def _run_listen_test(
    *,
    silence_ms: int,
    pre_roll_ms: int,
    threshold: float,
    device: str | None,
) -> None:
    parsed_device: int | str | None = device
    if device is not None and device.isdigit():
        parsed_device = int(device)

    event_bus = EventBus()
    vad = VoiceActivityDetector(
        threshold=threshold,
        silence_ms=silence_ms,
        pre_roll_ms=pre_roll_ms,
        bus=event_bus,
    )
    recorder = UtteranceRecorder(vad)
    utterances = 0

    console.print(
        "[bold cyan]Loupe listen-test[/bold cyan] — speaking into your default mic "
        f"(16 kHz mono, 30 ms frames, silence={silence_ms} ms, pre-roll={pre_roll_ms} ms). "
        "Press [bold]Ctrl+C[/bold] to stop."
    )

    with Live(
        _render_level_meter(-60.0, 0.0, speaking=False, utterances=0),
        console=console,
        refresh_per_second=20,
    ) as live:

        async def _on_start(event: Event) -> None:
            stamp = datetime.now().strftime("%H:%M:%S.%f")[:-3]
            prob = event.payload.get("probability", 0.0)
            live.console.print(
                f"[dim]{stamp}[/dim] [bold green]speech_start[/bold green] (vad={prob:.2f})"
            )

        async def _on_end(event: Event) -> None:
            stamp = datetime.now().strftime("%H:%M:%S.%f")[:-3]
            sil = event.payload.get("silence_ms", silence_ms)
            live.console.print(
                f"[dim]{stamp}[/dim] [bold red]speech_end[/bold red] (silence={sil:.0f} ms)"
            )

        event_bus.subscribe(EventType.SPEECH_START, _on_start)
        event_bus.subscribe(EventType.SPEECH_END, _on_end)

        async with MicStream(device=parsed_device) as mic:
            async for frame in mic:
                result, utterance = await recorder.feed(frame)
                if utterance is not None:
                    utterances += 1
                    duration_s = utterance.size / mic.sample_rate
                    live.console.print(
                        f"          [cyan]captured utterance #{utterances}[/cyan] "
                        f"({duration_s:.2f} s, {utterance.size} samples)"
                    )
                live.update(
                    _render_level_meter(
                        frame_dbfs(frame),
                        result.probability,
                        speaking=result.is_speech,
                        utterances=utterances,
                    )
                )


@app.command(name="listen-test")
def listen_test(
    silence_ms: int = typer.Option(700, help="Trailing silence in ms to end an utterance."),
    pre_roll_ms: int = typer.Option(300, help="Pre-roll buffer in ms kept before speech_start."),
    threshold: float = typer.Option(0.5, help="Silero VAD speech probability threshold."),
    device: str | None = typer.Option(None, help="Optional input device index or name."),
) -> None:
    """Show a live microphone level meter and print speech_start / speech_end events."""
    settings = load_settings()
    configure_logging(settings.log_level)
    try:
        asyncio.run(
            _run_listen_test(
                silence_ms=silence_ms,
                pre_roll_ms=pre_roll_ms,
                threshold=threshold,
                device=device,
            )
        )
    except KeyboardInterrupt:
        console.print("\n[dim]Stopped listen-test.[/dim]")


async def _run_hear(
    *,
    model: str,
    backend: str,
    silence_ms: int,
    pre_roll_ms: int,
    threshold: float,
    device: str | None,
    once: bool,
) -> None:
    parsed_device: int | str | None = device
    if device is not None and device.isdigit():
        parsed_device = int(device)

    event_bus = EventBus()
    vad = VoiceActivityDetector(
        threshold=threshold,
        silence_ms=silence_ms,
        pre_roll_ms=pre_roll_ms,
        bus=event_bus,
    )
    recorder = UtteranceRecorder(vad)
    stt_backend = create_stt_backend(model=model, backend=backend)
    stt = SpeechToText(backend=stt_backend, bus=event_bus)

    async def _on_transcript(event: Event) -> None:
        stamp = datetime.now().strftime("%H:%M:%S")
        text = event.payload.get("text", "")
        lang = event.payload.get("language", "en")
        dur = event.payload.get("duration", 0.0)
        console.print(
            f"[dim]{stamp}[/dim] [bold green]{text}[/bold green] [dim]({lang}, {dur:.2f}s)[/dim]"
        )

    event_bus.subscribe(EventType.TRANSCRIPT, _on_transcript)

    console.print(
        f"[bold cyan]Loupe hear[/bold cyan] — backend=[bold]{stt_backend.name}[/bold], "
        f"model=[bold]{model}[/bold]. Speak now; press [bold]Ctrl+C[/bold] to stop."
    )

    async with MicStream(device=parsed_device) as mic:
        async for _ in stt.transcribe_utterances(mic, recorder):
            if once:
                return


@app.command()
def hear(
    model: str | None = typer.Option(
        None,
        help="Whisper model size (defaults to config stt_model).",
    ),
    backend: str = typer.Option("auto", help="STT backend: auto, mlx, or faster."),
    silence_ms: int = typer.Option(700, help="Trailing silence in ms to end an utterance."),
    pre_roll_ms: int = typer.Option(300, help="Pre-roll buffer in ms kept before speech_start."),
    threshold: float = typer.Option(0.5, help="Silero VAD speech probability threshold."),
    device: str | None = typer.Option(None, help="Optional input device index or name."),
    once: bool = typer.Option(False, help="Exit after transcribing one utterance."),
) -> None:
    """Listen on the microphone and print transcribed speech."""
    settings = load_settings()
    configure_logging(settings.log_level)
    resolved_model = model or settings.stt_model
    try:
        asyncio.run(
            _run_hear(
                model=resolved_model,
                backend=backend,
                silence_ms=silence_ms,
                pre_roll_ms=pre_roll_ms,
                threshold=threshold,
                device=device,
                once=once,
            )
        )
    except KeyboardInterrupt:
        console.print("\n[dim]Stopped hear.[/dim]")


_SESSION_STYLES: dict[SessionState, str] = {
    SessionState.IDLE: "bold dim cyan",
    SessionState.LISTENING: "bold green",
    SessionState.THINKING: "bold blue",
    SessionState.SPEAKING: "bold magenta",
}


def _render_session_status(
    state: SessionState,
    *,
    wake_label: str,
    last_transcript: str,
    dbfs: float,
) -> Text:
    badge = Text()
    badge.append(f" [{state.value.upper():<9}] ", style=_SESSION_STYLES[state])
    badge.append(f"  wake={wake_label}", style="dim")
    badge.append(f"  level={dbfs:5.1f} dBFS", style="cyan")
    if last_transcript:
        badge.append(f"  last={last_transcript!r}", style="white")
    return badge


async def _run_session(
    *,
    model: str,
    backend: str,
    voice: str,
    tts_backend_name: str,
    provider_name: str,
    llm_model: str,
    ollama_host: str,
    hf_token: str | None,
    workspace: Path,
    port: int,
    no_server: bool,
    echo: bool,
    wake_word: str,
    wake_model_path: str | None,
    wake_threshold: float,
    vad_threshold: float,
    silence_ms: int,
    pre_roll_ms: int,
    follow_up_s: float,
    device: str | None,
) -> None:
    parsed_device: int | str | None = device
    if device is not None and device.isdigit():
        parsed_device = int(device)

    event_bus = EventBus()
    wake = WakeWordDetector(
        model_name=wake_word,
        model_path=wake_model_path,
        threshold=wake_threshold,
        bus=event_bus,
    )
    vad = VoiceActivityDetector(
        threshold=vad_threshold,
        silence_ms=silence_ms,
        pre_roll_ms=pre_roll_ms,
        bus=event_bus,
    )
    recorder = UtteranceRecorder(vad)
    stt_backend = create_stt_backend(model=model, backend=backend)
    stt = SpeechToText(backend=stt_backend, bus=event_bus)
    tts_backend = create_tts_backend(voice=voice, backend=tts_backend_name)
    speaker = Speaker(backend=tts_backend, bus=event_bus)

    registry: ToolRegistry | None = None
    memory: MemoryStore | None = None
    if echo:
        responder = echo_brain
        brain_label = "echo"
    else:
        gate = ConfirmationGate(bus=event_bus, speak=speaker.speak)
        registry = ToolRegistry(workspace=WorkspaceGuard(workspace), gate=gate)
        register_core_tools(registry)
        register_office_tools(registry, use_workspace_output=True)
        context = RecentContext()
        dictation = DictationSession(undo=registry.undo)
        last_created_file: Path | None = None
        provider = create_provider(
            provider=provider_name,
            model=llm_model,
            ollama_host=ollama_host,
            hf_token=hf_token,
        )
        memory = MemoryStore()
        session_id = memory.start_session(workspace)
        project_notes = load_project_notes(workspace)
        agent = Agent(
            provider=provider,
            tools=registry.to_agent_tools(),
            project_notes=project_notes,
            bus=event_bus,
        )

        async def _agent_reply(text: str) -> str:
            nonlocal last_created_file
            memory.add_message(session_id, "user", text)

            note = parse_remember_command(text)
            if note is not None:
                append_project_note(registry.workspace.root, note)
                agent.project_notes = load_project_notes(registry.workspace.root)
                reply_text = "Got it. I saved that to LOUPE.md."
                memory.add_message(session_id, "assistant", reply_text)
                return reply_text

            if is_yesterday_summary_phrase(text):
                summary = memory.summarize_last_session(exclude_session_id=session_id)
                if summary is None:
                    return "No previous session recorded yet."
                await event_bus.emit(
                    EventType.REPLY,
                    source="memory",
                    say=summary.say,
                    show=summary.show,
                )
                return summary.say

            if is_continue_session_phrase(text):
                resumed = memory.load_context_for_resume(exclude_session_id=session_id)
                if resumed is None:
                    return "No previous session to continue."
                prev_session, prev_history = resumed
                agent.load_history(prev_history)
                return f"Reloaded your last session in {prev_session.project}. What's next?"

            if is_stop_dictating_phrase(text) and dictation.active:
                return dictation.stop()

            if dictation.active:
                dictation.write(text)
                return ""

            if is_start_dictating_phrase(text):
                target = context.active_file or last_created_file
                if target is None:
                    return "Open or create a file first, then say start dictating."
                return dictation.start(target)

            if is_open_it_phrase(text) and last_created_file is not None:
                return open_output_file(last_created_file)

            if is_undo_phrase(text):
                snap = registry.undo.undo_last()
                if snap is None:
                    return "Nothing to undo."
                return f"Undid the last {snap.tool_name} action."

            if is_redo_phrase(text):
                snap = registry.undo.redo_last()
                if snap is None:
                    return "Nothing to redo."
                return f"Redid the last {snap.tool_name} action."

            ref = resolve_reference(text, context)
            if ref is not None and ref.question:
                return ref.question

            project = parse_open_project_command(text)
            if project is not None:
                found = resolve_project_path(project)
                if found is None:
                    return f"I couldn't find a project folder named {project}."
                registry.workspace.set_root(found)
                agent.project_notes = load_project_notes(found)
                # Strip the "open project X" prefix if the user chained another instruction.
                if "," in text:
                    remainder = text.split(",", 1)[1].strip()
                    if remainder:
                        reply = await agent.run(f"Workspace is now {found.name}. {remainder}")
                        return reply.say
                return f"Opened project {found.name}."

            prompt = text
            if ref is not None and ref.value is not None:
                hint = f"{ref.kind}={ref.value}"
                if ref.file:
                    hint += f" in {ref.file}"
                prompt = f"{text} [resolved reference: {hint}]"

            reply = await agent.run(prompt)
            memory.add_message(session_id, "assistant", reply.say)
            last_snap = registry.undo.last_snapshot
            if last_snap is not None and last_snap.backups:
                last_created_file = last_snap.backups[0].path
                created = not last_snap.backups[0].existed
                context.record_file(last_created_file, created=created)
                memory.record_file_touch(session_id, last_created_file, action=last_snap.tool_name)
                if created:
                    await event_bus.emit(
                        EventType.FILE_CREATED,
                        source="tools",
                        path=str(last_created_file),
                        name=last_created_file.name,
                    )
            return reply.say

        responder = _agent_reply
        brain_label = f"{provider.name}:{provider.model}"

    session = Session(
        bus=event_bus,
        follow_up_s=follow_up_s,
        on_transcript=responder,
        on_speak=speaker.speak,
        on_stop_speaking=speaker.stop,
    )
    last_transcript = ""

    server_info = f", api=http://{SERVER_HOST}:{port}" if not no_server else ""
    console.print(
        f"[bold cyan]Loupe run[/bold cyan] — wake=[bold]{wake.label}[/bold], "
        f"stt=[bold]{stt_backend.name}[/bold] ({model}), "
        f"brain=[bold]{brain_label}[/bold], "
        f"tts=[bold]{tts_backend.name}[/bold]{server_info}, follow-up={follow_up_s:.0f}s. "
        "Press [bold]Ctrl+C[/bold] to stop."
    )

    with Live(
        _render_session_status(
            session.state,
            wake_label=wake.label,
            last_transcript="",
            dbfs=-60.0,
        ),
        console=console,
        refresh_per_second=12,
    ) as live:

        def _refresh(dbfs: float = -60.0) -> None:
            live.update(
                _render_session_status(
                    session.state,
                    wake_label=wake.label,
                    last_transcript=last_transcript,
                    dbfs=dbfs,
                )
            )

        async def _on_state(event: Event) -> None:
            stamp = datetime.now().strftime("%H:%M:%S")
            src = str(event.payload.get("from", "?")).upper()
            dst = str(event.payload.get("to", "?")).upper()
            reason = str(event.payload.get("reason", ""))
            suffix = f" [dim]({reason})[/dim]" if reason else ""
            live.console.print(
                f"[dim]{stamp}[/dim] state [cyan]{src}[/cyan] -> [bold]{dst}[/bold]{suffix}"
            )
            _refresh()

        async def _on_transcript(event: Event) -> None:
            nonlocal last_transcript
            last_transcript = str(event.payload.get("text", ""))
            stamp = datetime.now().strftime("%H:%M:%S")
            live.console.print(f"[dim]{stamp}[/dim] [green]heard:[/green] {last_transcript}")
            _refresh()

        async def _on_reply(event: Event) -> None:
            show = str(event.payload.get("show", "")).strip()
            if show:
                live.console.print(Panel(show, title="Loupe (screen)", border_style="blue"))

        async def _on_speak(event: Event) -> None:
            stamp = datetime.now().strftime("%H:%M:%S")
            text = str(event.payload.get("text", ""))
            live.console.print(f"[dim]{stamp}[/dim] [magenta]loupe:[/magenta] {text}")

        async def _on_barge_in(_event: Event) -> None:
            stamp = datetime.now().strftime("%H:%M:%S")
            live.console.print(f"[dim]{stamp}[/dim] [bold yellow]barge-in[/bold yellow]")

        async def _on_confirm(event: Event) -> None:
            tool_name = str(event.payload.get("tool", "tool"))
            summary = str(event.payload.get("summary", ""))
            preview = str(event.payload.get("preview", "")).strip()
            body = f"{summary}\n\n{preview}" if preview else summary
            live.console.print(Panel(body, title=f"Confirm: {tool_name}", border_style="yellow"))

        def _on_latency(elapsed_s: float, met_goal: bool) -> None:
            color = "green" if met_goal else "yellow"
            badge = "OK" if met_goal else "SLOW"
            live.console.print(
                f"[dim]latency[/dim] end-of-speech -> first word: "
                f"[bold {color}]{elapsed_s:.2f}s[/bold {color}] "
                f"(goal < 2.0s) [{badge}]"
            )

        latency = LatencyTracker(goal_s=2.0, on_sample=_on_latency)
        latency.attach(event_bus)

        async def _on_cancel(event: Event) -> None:
            stamp = datetime.now().strftime("%H:%M:%S")
            reason = str(event.payload.get("reason", "cancel"))
            live.console.print(f"[dim]{stamp}[/dim] [bold red]cancelled[/bold red] ({reason})")

        event_bus.subscribe(EventType.STATE_CHANGE, _on_state)
        event_bus.subscribe(EventType.TRANSCRIPT, _on_transcript)
        event_bus.subscribe(EventType.REPLY, _on_reply)
        event_bus.subscribe(EventType.CONFIRM_REQUEST, _on_confirm)
        event_bus.subscribe(EventType.SPEAK, _on_speak)
        event_bus.subscribe(EventType.BARGE_IN, _on_barge_in)
        event_bus.subscribe(EventType.CANCEL, _on_cancel)

        async def _metered_frames(mic: MicStream):  # type: ignore[no-untyped-def]
            tick = 0
            async for frame in mic:
                level = frame_dbfs(frame)
                _refresh(level)
                tick += 1
                if tick % 3 == 0:
                    await event_bus.emit(
                        EventType.MIC_LEVEL,
                        source="ears.mic",
                        dbfs=round(level, 1),
                    )
                yield frame

        stop_server = asyncio.Event()
        server_task: asyncio.Task[None] | None = None
        if not no_server:
            api_app = create_app(
                bus=event_bus,
                session=session,
                registry=registry,
                memory=memory,
            )
            server_task = asyncio.create_task(serve_app(api_app, port=port, stop_event=stop_server))

        try:
            async with MicStream(device=parsed_device) as mic:
                await session.run(
                    _metered_frames(mic),
                    wake=wake,
                    recorder=recorder,
                    stt=stt,
                )
        except Exception as exc:
            spoken = friendly_error_message(exc)
            console.print(f"[bold red]{spoken}[/bold red]")
            await speaker.speak(spoken)
        finally:
            latency.detach(event_bus)
            stop_server.set()
            if server_task is not None:
                await server_task
            if memory is not None:
                memory.close()


@app.command()
def run(
    model: str | None = typer.Option(
        None,
        help="Whisper model size (defaults to config stt_model).",
    ),
    backend: str = typer.Option("auto", help="STT backend: auto, mlx, or faster."),
    voice: str | None = typer.Option(
        None,
        help="Piper voice name or .onnx path (defaults to config voice).",
    ),
    tts: str = typer.Option("auto", help="TTS backend: auto, piper, or say."),
    provider: str = typer.Option("ollama", help="LLM provider: ollama or hf."),
    llm_model: str | None = typer.Option(
        None,
        help="LLM model name (defaults to config llm_model).",
    ),
    workspace: str | None = typer.Option(
        None,
        help="Initial workspace root folder (defaults to current directory).",
    ),
    port: int = typer.Option(
        DEFAULT_SERVER_PORT,
        help="Localhost port for the FastAPI + WebSocket server (127.0.0.1 only).",
    ),
    no_server: bool = typer.Option(
        False,
        help="Disable the local FastAPI + WebSocket server.",
    ),
    echo: bool = typer.Option(False, help="Use legacy echo brain instead of the LLM agent."),
    wake_word: str | None = typer.Option(
        None,
        help="openWakeWord built-in model name (defaults to config wake_word).",
    ),
    wake_model_path: str | None = typer.Option(
        None,
        help="Path to a custom .onnx wake-word model (overrides wake_word).",
    ),
    wake_threshold: float = typer.Option(0.5, help="Wake-word detection threshold."),
    vad_threshold: float = typer.Option(0.5, help="Silero VAD speech probability threshold."),
    silence_ms: int = typer.Option(700, help="Trailing silence in ms to end an utterance."),
    pre_roll_ms: int = typer.Option(300, help="Pre-roll buffer in ms kept before speech_start."),
    follow_up_s: float = typer.Option(
        8.0,
        help="Seconds to stay in LISTENING after Loupe answers.",
    ),
    device: str | None = typer.Option(None, help="Optional input device index or name."),
) -> None:
    """Start the hands-free conversation loop and print live state transitions."""
    settings = load_settings()
    configure_logging(settings.log_level)
    try:
        asyncio.run(
            _run_session(
                model=model or settings.stt_model,
                backend=backend,
                voice=voice or settings.voice,
                tts_backend_name=tts,
                provider_name=provider,
                llm_model=llm_model or settings.llm_model,
                ollama_host=settings.ollama_host,
                hf_token=settings.hf_token.get_secret_value() if settings.hf_token else None,
                workspace=Path(workspace).expanduser() if workspace else Path.cwd(),
                port=port,
                no_server=no_server,
                echo=echo,
                wake_word=wake_word or settings.wake_word,
                wake_model_path=wake_model_path or settings.wake_model_path,
                wake_threshold=wake_threshold,
                vad_threshold=vad_threshold,
                silence_ms=silence_ms,
                pre_roll_ms=pre_roll_ms,
                follow_up_s=follow_up_s,
                device=device,
            )
        )
    except KeyboardInterrupt:
        console.print("\n[dim]Stopped Loupe.[/dim]")


@app.command()
def setup(
    skip_downloads: bool = typer.Option(
        False,
        help="Skip downloading Whisper, Piper, wake-word, and Ollama models.",
    ),
    non_interactive: bool = typer.Option(
        False,
        help="Do not prompt interactively for HF_TOKEN.",
    ),
) -> None:
    """First-run wizard: check mic, download models, pull Ollama LLM, and save HF_TOKEN."""
    settings = load_settings()
    configure_logging(settings.log_level)

    hf_token: str | None = None
    if not non_interactive:
        hf_token = typer.prompt(
            "Hugging Face HF_TOKEN (press Enter to skip for local-only mode)",
            default="",
            hide_input=True,
            show_default=False,
        )

    results = run_setup(skip_downloads=skip_downloads, hf_token=hf_token)

    table = Table(title=f"Loupe Setup (v{__version__})", show_lines=False)
    table.add_column("Step", style="bold cyan", no_wrap=True)
    table.add_column("Status", justify="center", no_wrap=True)
    table.add_column("Details")

    styles = {
        "OK": "bold green",
        "SKIP": "dim",
        "WARN": "bold yellow",
        "FAIL": "bold red",
    }
    for item in results:
        style = styles.get(item.status, "white")
        table.add_row(item.step, f"[{style}]{item.status}[/{style}]", item.details)

    console.print(table)
    if any(item.status == "FAIL" for item in results):
        raise typer.Exit(code=1)


@app.command()
def version() -> None:
    """Print the installed Loupe version."""
    console.print(f"loupe-agent {__version__}")


def main() -> None:
    """Entry point for the ``loupe`` console script."""
    app()


if __name__ == "__main__":
    main()

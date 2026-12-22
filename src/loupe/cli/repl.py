"""Lathe-inspired interactive terminal UI (banner, folder checks, and prompt_toolkit REPL)."""

from __future__ import annotations

import asyncio
import contextlib
import re
import subprocess
import webbrowser
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from prompt_toolkit import PromptSession
from prompt_toolkit.completion import Completer, Completion
from prompt_toolkit.document import Document
from prompt_toolkit.formatted_text import HTML
from prompt_toolkit.history import FileHistory
from prompt_toolkit.key_binding import KeyBindings
from pyfiglet import figlet_format
from rich import box
from rich.console import Console, Group
from rich.live import Live
from rich.markdown import Markdown
from rich.panel import Panel
from rich.table import Table
from rich.text import Text

from loupe import __version__
from loupe.brain import Agent, create_provider
from loupe.config import Settings, load_settings
from loupe.errors import friendly_error_message
from loupe.events import Event, EventBus, EventType
from loupe.memory import MemoryStore, load_project_notes
from loupe.mouth import Speaker, create_tts_backend
from loupe.server import (
    DEFAULT_SERVER_PORT,
    SERVER_HOST,
    UI_MISSING_MESSAGE,
    BackgroundServer,
    create_app,
    has_built_ui,
)
from loupe.session_modes import AgentSession, InputMode
from loupe.tools import (
    ConfirmationGate,
    ToolRegistry,
    WorkspaceGuard,
    register_core_tools,
)
from loupe.tools.office import register_office_tools

DEFAULT_HISTORY_PATH: Path = Path.home() / ".loupe" / "history"
_PROJECT_MARKERS: tuple[str, ...] = (
    ".git",
    "pyproject.toml",
    "package.json",
    "Cargo.toml",
    "go.mod",
    "LOUPE.md",
    "Makefile",
    "README.md",
)
_IGNORED_DIRS: frozenset[str] = frozenset(
    {".git", ".venv", "venv", "node_modules", "__pycache__", ".pytest_cache", "dist", "target"}
)
_AT_FILE_RE = re.compile(r"(?:^|\s)@([^\s]+)")

SLASH_COMMANDS: dict[str, str] = {
    "/help": "Show all slash commands and shortcuts.",
    "/type": "Switch input mode to typing (turns mic off).",
    "/voice": "Switch input mode to voice (wake word + speech).",
    "/speak": "Toggle spoken replies in typing mode (/speak on | off).",
    "/web": "Open the local browser UI at http://127.0.0.1:7420.",
    "/models": "List configured Brain, Planner, Vision, Speech, and Voice models.",
    "/mode": "Show or toggle the active input mode (/mode typing | voice).",
    "/clear": "Clear the terminal screen.",
    "/undo": "Restore files from the most recent write snapshot.",
    "/history": "Show recent messages from this session.",
    "/exit": "Exit the Loupe session.",
}


def build_banner(
    settings: Settings,
    *,
    mode: str = "typing",
    interface: str = "terminal",
) -> Panel:
    """Render the rounded magenta startup banner with ASCII logo and model bullets."""
    logo_raw = figlet_format("loupe", font="standard").rstrip("\n")
    logo = Text(logo_raw, style="bold magenta")
    tagline = Text("Talk, don't type. Or type.", style="italic bright_magenta")
    meta = Text(
        f"Loupe v{__version__} · Input: {mode} · Interface: {interface}",
        style="bold white",
    )

    brain_label = (
        f"hf:{settings.llm_model}"
        if settings.hf_token is not None and "/" in settings.llm_model
        else f"ollama:{settings.llm_model}"
    )
    models = Text()
    for label, color, value in (
        ("Brain", "bold cyan", brain_label),
        ("Planner", "bold blue", settings.llm_model),
        ("Vision", "bold yellow", settings.vlm_model),
        ("Speech", "bold green", f"whisper ({settings.stt_model})"),
        ("Voice", "bold magenta", f"piper ({settings.voice})"),
    ):
        models.append("  • ", style="dim")
        models.append(f"{label}: ", style=color)
        models.append(f"{value}\n", style="white")

    hint = Text(
        "Type /help for commands, @file to attach files, /voice to talk, "
        "/web to open in browser, Ctrl+D to exit.",
        style="dim",
    )

    body = Group(logo, tagline, Text(""), meta, Text(""), models, hint)
    return Panel(
        body,
        border_style="magenta",
        box=box.ROUNDED,
        padding=(1, 3),
    )


def is_project_folder(cwd: Path) -> bool:
    """Return True if ``cwd`` looks like a software/document project root."""
    return any((cwd / marker).exists() for marker in _PROJECT_MARKERS)


def is_git_repo(cwd: Path) -> bool:
    """Return True if ``cwd`` (or an ancestor) contains a ``.git`` directory or file."""
    return any((parent / ".git").exists() for parent in (cwd, *cwd.parents))


def check_startup_folder(
    cwd: Path,
    console: Console,
    *,
    prompt_fn: Callable[[str], str] = input,
    init_git_fn: Callable[[Path], bool] | None = None,
) -> bool:
    """Check project & git status on startup; return whether git undo checkpoints are active."""
    if not is_project_folder(cwd):
        console.print(
            "[yellow]Not in a project folder — cd into a project for full features.[/yellow]"
        )

    if is_git_repo(cwd):
        return True

    try:
        answer = prompt_fn("Initialize git repository now? [y/N] ").strip().lower()
    except (EOFError, KeyboardInterrupt):
        answer = "n"

    if answer in ("y", "yes"):
        ok = init_git_fn(cwd) if init_git_fn is not None else _default_git_init(cwd)
        if ok:
            console.print("[green]Initialized git repository.[/green]")
            return True
        console.print(
            "[yellow]Could not initialize git repository — undo checkpoints are disabled.[/yellow]"
        )
        return False

    console.print("[yellow]Warning: undo checkpoints are disabled without git.[/yellow]")
    return False


def _default_git_init(cwd: Path) -> bool:
    try:
        proc = subprocess.run(
            ["git", "init"],
            cwd=str(cwd),
            capture_output=True,
            text=True,
            timeout=10,
            check=False,
        )
        return proc.returncode == 0
    except (OSError, subprocess.SubprocessError):
        return False


def render_diff(diff: str) -> Text:
    """Colorize a unified diff with green additions, red removals, and cyan headers."""
    text = Text()
    for line in diff.splitlines():
        if line.startswith("+") and not line.startswith("+++"):
            text.append(line + "\n", style="green")
        elif line.startswith("-") and not line.startswith("---"):
            text.append(line + "\n", style="red")
        elif line.startswith("@@"):
            text.append(line + "\n", style="bold cyan")
        else:
            text.append(line + "\n", style="dim")
    return text


def format_tool_step(tool_name: str, arguments: dict[str, Any]) -> Text:
    """Format a dim single-line tool step indicator like ``▸ read_file src/app.py``."""
    target = (
        arguments.get("path")
        or arguments.get("command")
        or arguments.get("query")
        or arguments.get("filename")
        or ""
    )
    suffix = f" {target}" if target else ""
    return Text(f"▸ {tool_name}{suffix}", style="dim")


def _iter_workspace_files(root: Path, *, limit: int = 300) -> list[str]:
    results: list[str] = []
    if not root.is_dir():
        return results
    for path in sorted(root.rglob("*")):
        if len(results) >= limit:
            break
        rel_parts = path.relative_to(root).parts
        if any(part in _IGNORED_DIRS for part in rel_parts):
            continue
        if path.is_file():
            results.append(str(path.relative_to(root)))
    return results


class AtFileCompleter(Completer):
    """Completes ``@path`` references against files inside the active workspace."""

    def __init__(self, workspace_root: Path) -> None:
        self.workspace_root = workspace_root

    def get_completions(self, document: Document, complete_event: Any) -> Any:
        before = document.text_before_cursor
        match = re.search(r"@([^\s]*)$", before)
        if not match:
            return
        prefix = match.group(1)
        start_pos = -len(prefix)
        for rel in _iter_workspace_files(self.workspace_root):
            if prefix.lower() in rel.lower():
                yield Completion(rel, start_position=start_pos)


def attach_at_files(message: str, workspace: WorkspaceGuard) -> tuple[str, list[str]]:
    """Expand ``@path`` tokens by reading referenced workspace files into the prompt."""
    attached: list[str] = []
    sections: list[str] = []

    for match in _AT_FILE_RE.finditer(message):
        rel = match.group(1)
        try:
            target = workspace.resolve(rel)
        except Exception:
            continue
        if not target.is_file():
            continue
        content = target.read_text(encoding="utf-8", errors="replace")
        attached.append(rel)
        sections.append(f"--- Attached file: {rel} ---\n{content[:8000]}")

    if not sections:
        return message, []
    return f"{message}\n\n" + "\n\n".join(sections), attached


def build_key_bindings() -> KeyBindings:
    """Bind ``Alt+Enter`` (Escape+Enter) to insert a newline in the prompt."""
    kb = KeyBindings()

    @kb.add("escape", "enter")
    def _newline(event: Any) -> None:
        event.current_buffer.insert_text("\n")

    return kb


@dataclass
class ReplState:
    """Mutable state shared across REPL turns and slash commands."""

    settings: Settings
    cwd: Path
    mode: str = "typing"
    interface: str = "terminal"
    git_enabled: bool = True
    port: int = DEFAULT_SERVER_PORT
    history: list[tuple[str, str]] = field(default_factory=list)


def handle_slash_command(
    raw: str,
    state: ReplState,
    console: Console,
    *,
    registry: ToolRegistry | None = None,
    agent_session: AgentSession | None = None,
    open_browser: Callable[[str], Any] = webbrowser.open,
) -> bool:
    """Execute one slash command; return ``True`` when the REPL should exit."""
    parts = raw.strip().split(maxsplit=1)
    cmd = parts[0].lower()
    arg = parts[1].strip() if len(parts) > 1 else ""

    if cmd == "/help":
        table = Table(title="Loupe Slash Commands", box=box.ROUNDED, border_style="magenta")
        table.add_column("Command", style="bold magenta", no_wrap=True)
        table.add_column("Description")
        for name, desc in SLASH_COMMANDS.items():
            table.add_row(name, desc)
        console.print(table)
        return False

    if cmd == "/type":
        state.mode = "typing"
        if agent_session is not None:
            agent_session.set_mode(InputMode.TYPING)
        console.print("[cyan]Switched input mode to [bold]typing[/bold] (mic off).[/cyan]")
        return False

    if cmd == "/voice":
        state.mode = "voice"
        if agent_session is not None:
            agent_session.set_mode(InputMode.VOICE)
        console.print(
            "[magenta]Switched input mode to [bold]voice[/bold] "
            "(wake word + speech active).[/magenta]"
        )
        return False

    if cmd == "/speak":
        choice = arg.lower()
        if choice == "on":
            if agent_session is not None:
                agent_session.set_speak_replies(True)
            console.print("[green]Spoken replies turned [bold]on[/bold] for typing mode.[/green]")
        elif choice == "off":
            if agent_session is not None:
                agent_session.set_speak_replies(False)
            console.print("[cyan]Spoken replies turned [bold]off[/bold] for typing mode.[/cyan]")
        else:
            status = "on" if (agent_session is not None and agent_session.should_speak) else "off"
            console.print(f"Spoken replies: [bold]{status}[/bold] (use /speak on | off)")
        return False

    if cmd == "/mode":
        if arg.lower() in ("typing", "type"):
            state.mode = "typing"
            if agent_session is not None:
                agent_session.set_mode(InputMode.TYPING)
        elif arg.lower() in ("voice", "mic"):
            state.mode = "voice"
            if agent_session is not None:
                agent_session.set_mode(InputMode.VOICE)
        elif arg:
            console.print(f"[red]Unknown mode '{arg}'. Use 'typing' or 'voice'.[/red]")
            return False
        console.print(f"Current mode: [bold magenta]{state.mode}[/bold magenta]")
        return False

    if cmd == "/web":
        url = f"http://{SERVER_HOST}:{state.port}"
        state.interface = "browser"
        if not has_built_ui():
            console.print(f"[yellow]{UI_MISSING_MESSAGE}[/yellow]")
        console.print(f"[bold green]Loupe web UI: {url}[/bold green]")
        with contextlib.suppress(Exception):
            open_browser(url)
        return False

    if cmd == "/models":
        s = state.settings
        console.print("[bold]Configured models:[/bold]")
        console.print(f"  • [bold cyan]Brain:[/bold cyan] {s.llm_model}")
        console.print(f"  • [bold blue]Planner:[/bold blue] {s.llm_model}")
        console.print(f"  • [bold yellow]Vision:[/bold yellow] {s.vlm_model}")
        console.print(f"  • [bold green]Speech:[/bold green] whisper ({s.stt_model})")
        console.print(f"  • [bold magenta]Voice:[/bold magenta] piper ({s.voice})")
        return False

    if cmd == "/clear":
        console.clear()
        return False

    if cmd == "/undo":
        if registry is None:
            console.print("[yellow]No workspace registry active.[/yellow]")
            return False
        snap = registry.undo.undo_last()
        if snap is None:
            console.print("[dim]Nothing to undo.[/dim]")
        else:
            console.print(f"[green]Undid last {snap.tool_name} action.[/green]")
        return False

    if cmd == "/history":
        if not state.history:
            console.print("[dim]No messages in this session yet.[/dim]")
            return False
        for role, content in state.history[-10:]:
            color = "white" if role == "user" else "magenta"
            console.print(f"[{color}][bold]{role}:[/bold] {content}[/{color}]")
        return False

    if cmd == "/exit":
        console.print("[magenta]Exiting Loupe session. Goodbye![/magenta]")
        return True

    console.print(f"[bold red]Unknown slash command: {cmd}[/bold red] — try /help")
    return False


async def _stream_markdown(console: Console, text: str) -> None:
    """Render assistant output progressively as Rich Markdown."""
    if not text.strip():
        return
    words = text.split(" ")
    if len(words) <= 12:
        console.print(Markdown(text))
        return
    acc: list[str] = []
    with Live(Markdown(""), console=console, refresh_per_second=20) as live:
        for idx, word in enumerate(words):
            acc.append(word)
            if idx % 6 == 0 or idx == len(words) - 1:
                live.update(Markdown(" ".join(acc)))
                await asyncio.sleep(0.01)


async def _repl_loop(
    *,
    cwd: Path,
    mode: str,
    web: bool,
    settings: Settings,
    console: Console,
) -> None:
    state = ReplState(
        settings=settings,
        cwd=cwd,
        mode=mode,
        interface="browser" if web else "terminal",
    )
    console.print(build_banner(settings, mode=state.mode, interface=state.interface))
    state.git_enabled = check_startup_folder(cwd, console)

    if web:
        handle_slash_command("/web", state, console)

    event_bus = EventBus()
    gate = ConfirmationGate(bus=event_bus, timeout_s=15.0)
    registry = ToolRegistry(workspace=WorkspaceGuard(cwd), gate=gate)
    register_core_tools(registry)
    register_office_tools(registry, use_workspace_output=True)

    memory = MemoryStore()
    session_id = memory.start_session(cwd)
    provider = create_provider(
        provider="ollama",
        model=settings.llm_model,
        ollama_host=settings.ollama_host,
        hf_token=settings.hf_token.get_secret_value() if settings.hf_token else None,
    )
    agent = Agent(
        provider=provider,
        tools=registry.to_agent_tools(),
        project_notes=load_project_notes(cwd),
        bus=event_bus,
    )

    speaker = Speaker(backend=create_tts_backend(voice=settings.voice), bus=event_bus)

    def _keyboard_confirm(summary: str) -> bool:
        console.print(f"[bold yellow]{summary}[/bold yellow]")
        try:
            ans = input("Proceed? [y/N] ").strip().lower()
        except (EOFError, KeyboardInterrupt):
            return False
        return ans in ("y", "yes")

    agent_session = AgentSession(
        agent=agent,
        registry=registry,
        bus=event_bus,
        memory=memory,
        session_id=session_id,
        speaker=speaker,
        mode=InputMode(mode),
        on_voice_transcript=lambda line: console.print(f"[bold white]{line}[/bold white]"),
        on_keyboard_confirm=_keyboard_confirm,
    )
    agent_session.bind_loop(asyncio.get_running_loop())
    if mode == "voice":
        agent_session.start_voice()

    web_server: BackgroundServer | None = None

    def _start_web_server() -> bool:
        nonlocal web_server
        if web_server is not None and web_server.is_running and web_server.port is not None:
            state.port = web_server.port
            return True
        try:
            api_app = create_app(
                bus=event_bus,
                agent_session=agent_session,
                registry=registry,
                memory=memory,
            )
            srv = BackgroundServer(api_app, preferred_port=state.port)
            url = srv.start(ready_timeout_s=10.0)
            web_server = srv
            state.port = srv.port or state.port
            if not has_built_ui():
                console.print(f"[yellow]{UI_MISSING_MESSAGE}[/yellow]")
            console.print(f"[bold green]Loupe web UI: {url}[/bold green]")
            return True
        except Exception as exc:
            console.print(f"[bold red]Failed to start Loupe web server:\n{exc}[/bold red]")
            return False

    async def _on_transcript_mirror(event: Event) -> None:
        if event.source == "browser":
            text = str(event.payload.get("text", "")).strip()
            if text:
                console.print(f"[cyan]browser>[/cyan] {text}")

    async def _on_tool_call(event: Event) -> None:
        name = str(event.payload.get("tool", "tool"))
        args = event.payload.get("arguments") or {}
        console.print(format_tool_step(name, args if isinstance(args, dict) else {}))

    async def _on_confirm(event: Event) -> None:
        preview = event.payload.get("preview")
        if isinstance(preview, str) and ("@@" in preview or preview.startswith(("---", "+++"))):
            console.print(render_diff(preview))
        elif isinstance(preview, str) and preview.strip():
            console.print(Text(preview, style="dim"))

    event_bus.subscribe(EventType.TRANSCRIPT, _on_transcript_mirror)
    event_bus.subscribe(EventType.TOOL_CALL, _on_tool_call)
    event_bus.subscribe(EventType.CONFIRM_REQUEST, _on_confirm)

    if web and _start_web_server():
        url = f"http://{SERVER_HOST}:{state.port}"
        state.interface = "browser"
        with contextlib.suppress(Exception):
            webbrowser.open(url)

    DEFAULT_HISTORY_PATH.parent.mkdir(parents=True, exist_ok=True)
    prompt_session: PromptSession[str] = PromptSession(
        history=FileHistory(str(DEFAULT_HISTORY_PATH)),
        completer=AtFileCompleter(cwd),
        key_bindings=build_key_bindings(),
        bottom_toolbar=lambda: f" {agent_session.toolbar_text()} ",
    )

    try:
        while True:
            try:
                user_input = await prompt_session.prompt_async(
                    HTML("<ansimagenta><b>loupe&gt;</b></ansimagenta> ")
                )
            except KeyboardInterrupt:
                console.print("[dim]Cancelled.[/dim]")
                continue
            except EOFError:
                console.print("[magenta]Exiting Loupe session. Goodbye![/magenta]")
                break

            text = user_input.strip()
            if not text:
                continue

            if text.startswith("/"):
                if text.split(maxsplit=1)[0].lower() == "/web":
                    if _start_web_server():
                        state.interface = "browser"
                        with contextlib.suppress(Exception):
                            webbrowser.open(f"http://{SERVER_HOST}:{state.port}")
                    continue
                if handle_slash_command(
                    text,
                    state,
                    console,
                    registry=registry,
                    agent_session=agent_session,
                ):
                    break
                continue

            prompt, attached = attach_at_files(text, registry.workspace)
            if attached:
                console.print(Text(f"attached: {', '.join(attached)}", style="dim"))

            task = asyncio.create_task(
                agent_session.handle_input(prompt, source="keyboard", display_text=text)
            )
            try:
                with console.status("[blue]thinking…[/blue]", spinner="dots"):
                    reply = await task
            except KeyboardInterrupt:
                task.cancel()
                with contextlib.suppress(asyncio.CancelledError):
                    await task
                console.print("[yellow]Cancelled current task.[/yellow]")
                continue
            except Exception as exc:
                msg = friendly_error_message(exc)
                console.print(f"[bold red]{msg}[/bold red]")
                continue

            state.history = list(agent_session.history)
            await _stream_markdown(console, reply.show or reply.say)
    finally:
        if web_server is not None:
            web_server.stop()
        agent_session.close()


def run_repl(
    *,
    cwd: Path | None = None,
    mode: str = "typing",
    web: bool = False,
    settings: Settings | None = None,
    console: Console | None = None,
) -> None:
    """Run the interactive ``loupe>`` REPL synchronously."""
    target = (cwd or Path.cwd()).expanduser().resolve()
    cfg = settings or load_settings()
    out = console or Console()
    with contextlib.suppress(KeyboardInterrupt):
        asyncio.run(_repl_loop(cwd=target, mode=mode, web=web, settings=cfg, console=out))

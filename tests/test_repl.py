"""Tests for Phase 20 Lathe-style terminal UI (loupe/cli/repl.py)."""

from __future__ import annotations

from io import StringIO
from pathlib import Path

from prompt_toolkit.document import Document
from rich.console import Console

from loupe.cli.repl import (
    AtFileCompleter,
    ReplState,
    attach_at_files,
    build_banner,
    check_startup_folder,
    format_tool_step,
    handle_slash_command,
    is_git_repo,
    is_project_folder,
    render_diff,
)
from loupe.config import Settings
from loupe.tools import WorkspaceGuard


def _capture_console() -> tuple[Console, StringIO]:
    buf = StringIO()
    return Console(file=buf, force_terminal=False, width=100), buf


def test_banner_renders_logo_tagline_version_models_and_hint() -> None:
    settings = Settings(
        _env_file=None,  # type: ignore[call-arg]
        llm_model="qwen2.5-coder:7b",
        vlm_model="qwen2.5vl:7b",
        stt_model="small.en",
        voice="en_US-lessac-medium",
    )
    console, buf = _capture_console()
    console.print(build_banner(settings, mode="typing", interface="terminal"))
    out = buf.getvalue()

    assert "Talk, don't type. Or type." in out
    assert "Loupe v1.1.0 · Input: typing · Interface: terminal" in out
    assert "Brain:" in out and "qwen2.5-coder:7b" in out
    assert "Planner:" in out
    assert "Vision:" in out and "qwen2.5vl:7b" in out
    assert "Speech:" in out and "small.en" in out
    assert "Voice:" in out and "en_US-lessac-medium" in out
    assert "/help" in out and "@file" in out and "/voice" in out and "/web" in out


def test_folder_and_git_startup_checks(tmp_path: Path) -> None:
    bare = tmp_path / "empty_dir"
    bare.mkdir()
    assert not is_project_folder(bare)
    assert not is_git_repo(bare)

    console, buf = _capture_console()
    git_ok = check_startup_folder(bare, console, prompt_fn=lambda _p: "n")
    assert not git_ok
    out = buf.getvalue()
    assert "Not in a project folder" in out
    assert "undo checkpoints are disabled" in out

    # Confirming git init delegates cleanly.
    proj = tmp_path / "proj"
    proj.mkdir()
    (proj / "pyproject.toml").write_text("[project]\nname='x'\n", encoding="utf-8")
    assert is_project_folder(proj)
    console2, buf2 = _capture_console()
    assert check_startup_folder(
        proj, console2, prompt_fn=lambda _p: "y", init_git_fn=lambda _: True
    )
    assert "Initialized git repository" in buf2.getvalue()


def test_at_file_completer_and_attachment(tmp_path: Path) -> None:
    src = tmp_path / "src"
    src.mkdir()
    app_file = src / "app.py"
    app_file.write_text("print('hello')\n", encoding="utf-8")

    completer = AtFileCompleter(tmp_path)
    doc = Document("explain @app")
    matches = [c.text for c in completer.get_completions(doc, None)]
    assert "src/app.py" in matches

    expanded, attached = attach_at_files("check @src/app.py please", WorkspaceGuard(tmp_path))
    assert attached == ["src/app.py"]
    assert "print('hello')" in expanded


def test_tool_step_and_diff_rendering() -> None:
    step = format_tool_step("read_file", {"path": "src/app.py"})
    assert step.plain == "▸ read_file src/app.py"

    diff_text = render_diff("@@ -1,1 +1,1 @@\n-old\n+new\n")
    assert "-old" in diff_text.plain
    assert "+new" in diff_text.plain
    assert any(s.style == "red" for s in diff_text.spans)
    assert any(s.style == "green" for s in diff_text.spans)


def test_slash_commands_and_exit(tmp_path: Path) -> None:
    settings = Settings(_env_file=None)  # type: ignore[call-arg]
    state = ReplState(settings=settings, cwd=tmp_path)
    console, buf = _capture_console()

    assert not handle_slash_command("/help", state, console)
    assert "/voice" in buf.getvalue()

    assert not handle_slash_command("/voice", state, console)
    assert state.mode == "voice"

    assert not handle_slash_command("/type", state, console)
    assert state.mode == "typing"

    opened: list[str] = []
    assert not handle_slash_command("/web", state, console, open_browser=opened.append)
    assert opened == ["http://127.0.0.1:7420"]

    assert not handle_slash_command("/models", state, console)
    assert not handle_slash_command("/mode typing", state, console)
    assert not handle_slash_command("/history", state, console)
    assert not handle_slash_command("/clear", state, console)
    assert not handle_slash_command("/bogus", state, console)
    assert "Unknown slash command" in buf.getvalue()

    assert handle_slash_command("/exit", state, console)
    assert "Exiting Loupe session. Goodbye!" in buf.getvalue()

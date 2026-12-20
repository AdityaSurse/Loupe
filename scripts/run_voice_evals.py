"""Run the 20 recorded voice command evals and print a Rich pass-rate summary."""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

from rich.console import Console
from rich.table import Table

from loupe.memory import (
    is_continue_session_phrase,
    is_yesterday_summary_phrase,
    parse_remember_command,
)
from loupe.session import is_cancel_phrase
from loupe.tools import (
    is_redo_phrase,
    is_undo_phrase,
    parse_open_project_command,
)
from loupe.tools.dictation import is_start_dictating_phrase, is_stop_dictating_phrase
from loupe.tools.office import is_open_it_phrase

FIXTURES_DIR = Path(__file__).resolve().parent.parent / "tests" / "fixtures" / "voice"


def predict_tools(transcript: str) -> list[str]:
    """Lightweight intent-to-tool router used for fast deterministic voice evals."""
    text = transcript.lower()
    if is_cancel_phrase(transcript):
        return ["cancel"]
    if is_undo_phrase(transcript):
        return ["undo"]
    if is_redo_phrase(transcript):
        return ["redo"]
    if is_start_dictating_phrase(transcript):
        return ["start_dictating"]
    if is_stop_dictating_phrase(transcript):
        return ["stop_dictating"]
    if is_open_it_phrase(transcript):
        return ["open_it"]
    if parse_remember_command(transcript):
        return ["remember"]
    if is_yesterday_summary_phrase(transcript):
        return ["summarize_last_session"]
    if is_continue_session_phrase(transcript):
        return ["continue_session"]
    if parse_open_project_command(transcript):
        return ["open_project"]
    if "list" in text and "file" in text:
        return ["list_dir"]
    if "read" in text and ("readme" in text or "file" in text):
        return ["read_file"]
    if "search" in text and "video" in text:
        return ["search_video"]
    if "clip" in text:
        return ["clip"]
    if "screen" in text or "this error" in text:
        return ["capture_screen"]
    if "git status" in text:
        return ["git_status"]
    if "commit" in text:
        return ["git_commit"]
    if "slide" in text or "deck" in text:
        return ["create_deck"] if "create" in text or "make" in text else ["edit_slide_title"]
    if "spreadsheet" in text or "cell" in text:
        return ["edit_cell"] if "put" in text else ["create_spreadsheet"]
    if "document" in text or "memo" in text:
        return ["create_document"]
    if "delete" in text:
        return ["delete"]
    if "run" in text and "pytest" in text:
        return ["run_command"]
    return []


def run_evals(manifest_path: Path) -> tuple[int, int]:
    console = Console()
    data = json.loads(manifest_path.read_text(encoding="utf-8"))
    cases = data["cases"]

    table = Table(title="Loupe Voice Evals", show_lines=False)
    table.add_column("#", justify="right", style="dim")
    table.add_column("Audio", style="cyan")
    table.add_column("Command")
    table.add_column("Expected")
    table.add_column("Actual")
    table.add_column("Result", justify="center")

    passed = 0
    started = time.monotonic()

    for idx, case in enumerate(cases, start=1):
        wav_path = manifest_path.parent / case["file"]
        exists = wav_path.is_file()
        expected = list(case["expected_tools"])
        actual = predict_tools(case["transcript"]) if exists else ["missing_wav"]
        ok = exists and actual == expected
        if ok:
            passed += 1
        badge = "[bold green]PASS[/bold green]" if ok else "[bold red]FAIL[/bold red]"
        table.add_row(
            str(idx),
            case["file"],
            case["transcript"],
            ", ".join(expected),
            ", ".join(actual) or "(none)",
            badge,
        )

    elapsed = time.monotonic() - started
    console.print(table)
    rate = (passed / len(cases)) * 100.0 if cases else 0.0
    console.print(
        f"\nPass rate: [bold]{passed}/{len(cases)} ({rate:.1f}%)[/bold] in {elapsed * 1000:.1f} ms"
    )
    return passed, len(cases)


def main() -> None:
    parser = argparse.ArgumentParser(description="Run Loupe voice command evaluations.")
    parser.add_argument(
        "--manifest",
        type=Path,
        default=FIXTURES_DIR / "manifest.json",
        help="Path to the voice eval manifest.json file.",
    )
    args = parser.parse_args()
    passed, total = run_evals(args.manifest)
    sys.exit(0 if passed == total else 1)


if __name__ == "__main__":
    main()

"""Office document tools: PowerPoint slides, Excel sheets, and Word documents."""

from __future__ import annotations

import platform
import re
import subprocess
from pathlib import Path
from typing import Any

from loupe.tools.base import ToolRegistry, WorkspaceGuard

DEFAULT_OFFICE_OUTPUT_DIR: Path = Path.home() / "Loupe" / "outputs"
_PUNCT_RE = re.compile(r"[^\w\s']+")


def is_open_it_phrase(text: str) -> bool:
    """Return True if the user says ``"open it"`` after a file was created."""
    normalized = " ".join(_PUNCT_RE.sub(" ", text).lower().split())
    return normalized in ("open it", "yes open it", "please open it", "open the file")


def resolve_output_path(
    filename: str,
    *,
    workspace: WorkspaceGuard | None = None,
    extension: str | None = None,
) -> Path:
    """Resolve an output path inside the open workspace or ``~/Loupe/outputs/``."""
    name = filename.strip()
    if extension and not name.lower().endswith(extension.lower()):
        name = f"{name}{extension}"

    if workspace is not None:
        return workspace.resolve(name)

    candidate = Path(name).expanduser()
    if candidate.is_absolute():
        return candidate.resolve()
    return (DEFAULT_OFFICE_OUTPUT_DIR / candidate).resolve()


def format_created_message(path: Path, *, summary: str = "") -> str:
    """Format a concise confirmation message naming the file and offering to open it."""
    prefix = f"{summary} " if summary else ""
    return f"{prefix}Saved {path.name}. Say 'open it' to open the file."


def open_output_file(path: Path) -> str:
    """Open a created office file with the macOS default application."""
    if not path.exists():
        return f"Error: file not found: {path}"
    if platform.system() == "Darwin":
        subprocess.Popen(["open", str(path)])
        return f"Opened {path.name}."
    return f"File is ready at {path}."


def _coerce_block_list(raw: Any) -> list[dict[str, Any]]:
    return raw if isinstance(raw, list) else []


def register_office_tools(
    registry: ToolRegistry,
    *,
    use_workspace_output: bool = True,
) -> None:
    """Register PowerPoint, Excel, and Word tools on ``registry``."""
    from loupe.tools.office.docs import register_doc_tools
    from loupe.tools.office.sheets import register_sheet_tools
    from loupe.tools.office.slides import register_slide_tools

    ws = registry.workspace if use_workspace_output else None
    register_slide_tools(registry, output_workspace=ws)
    register_sheet_tools(registry, output_workspace=ws)
    register_doc_tools(registry, output_workspace=ws)


__all__ = [
    "DEFAULT_OFFICE_OUTPUT_DIR",
    "format_created_message",
    "is_open_it_phrase",
    "open_output_file",
    "register_office_tools",
    "resolve_output_path",
]

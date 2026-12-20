"""Tool decorator, safety layer, core file/shell/git tools, and project switching."""

from __future__ import annotations

import re
from pathlib import Path

from loupe.tools.base import (
    DEFAULT_AUDIT_DIR,
    DEFAULT_CONFIRM_TIMEOUT_S,
    AuditLog,
    ConfirmationDeniedError,
    ConfirmationGate,
    FileBackup,
    RiskLevel,
    ToolDefinition,
    ToolRegistry,
    UndoManager,
    UndoSnapshot,
    WorkspaceGuard,
    WorkspaceViolationError,
    get_tool_definition,
    is_redo_phrase,
    is_undo_phrase,
    parse_confirmation,
    tool,
)
from loupe.tools.dictation import (
    DictationSession,
    convert_spoken_symbols,
    is_start_dictating_phrase,
    is_stop_dictating_phrase,
)
from loupe.tools.files import apply_unified_diff, register_file_tools
from loupe.tools.git import is_valid_commit_message, register_git_tools
from loupe.tools.shell import (
    DEFAULT_SHELL_TIMEOUT_S,
    OutputCallback,
    check_command_blocklist,
    execute_shell_command,
    register_shell_tools,
)

_OPEN_PROJECT_RE = re.compile(
    r"^(?:(?:hey|ok|okay|loupe|please)[,\s]+)*open\s+project\s+([a-zA-Z0-9._-]+)",
    re.IGNORECASE,
)


def parse_open_project_command(text: str) -> str | None:
    """Extract ``<name>`` from a spoken ``"open project <name>"`` command."""
    match = _OPEN_PROJECT_RE.match(text.strip())
    return match.group(1) if match else None


def resolve_project_path(
    name: str,
    *,
    search_roots: list[Path] | None = None,
) -> Path | None:
    """Locate a project folder named ``name`` across common local project roots."""
    direct = Path(name).expanduser()
    if direct.is_dir():
        return direct.resolve()

    roots = search_roots or [
        Path.cwd(),
        Path.home() / "Documents",
        Path.home() / "Projects",
        Path.home() / "Developer",
        Path.home() / "code",
        Path.home(),
    ]
    target_lower = name.lower()
    for root in roots:
        if not root.is_dir():
            continue
        exact = root / name
        if exact.is_dir():
            return exact.resolve()
        for child in root.iterdir():
            if child.is_dir() and child.name.lower() == target_lower:
                return child.resolve()
    return None


def register_core_tools(
    registry: ToolRegistry,
    *,
    shell_timeout_s: float = DEFAULT_SHELL_TIMEOUT_S,
    on_shell_output: OutputCallback | None = None,
) -> None:
    """Register all Phase 9 file, shell, and git tools on ``registry``."""
    register_file_tools(registry)
    register_shell_tools(registry, timeout_s=shell_timeout_s, on_output=on_shell_output)
    register_git_tools(registry)


__all__ = [
    "DEFAULT_AUDIT_DIR",
    "DEFAULT_CONFIRM_TIMEOUT_S",
    "DEFAULT_SHELL_TIMEOUT_S",
    "AuditLog",
    "ConfirmationDeniedError",
    "ConfirmationGate",
    "DictationSession",
    "FileBackup",
    "OutputCallback",
    "RiskLevel",
    "ToolDefinition",
    "ToolRegistry",
    "UndoManager",
    "UndoSnapshot",
    "WorkspaceGuard",
    "WorkspaceViolationError",
    "apply_unified_diff",
    "check_command_blocklist",
    "convert_spoken_symbols",
    "execute_shell_command",
    "get_tool_definition",
    "is_redo_phrase",
    "is_start_dictating_phrase",
    "is_stop_dictating_phrase",
    "is_undo_phrase",
    "is_valid_commit_message",
    "parse_confirmation",
    "parse_open_project_command",
    "register_core_tools",
    "register_file_tools",
    "register_git_tools",
    "register_shell_tools",
    "resolve_project_path",
    "tool",
]

"""Shell execution tool with 60s timeout, streamed output, blocklist, and DESTRUCTIVE risk."""

from __future__ import annotations

import asyncio
import contextlib
import re
from collections.abc import Awaitable, Callable

from loupe.tools.base import RiskLevel, ToolRegistry, WorkspaceGuard, tool

DEFAULT_SHELL_TIMEOUT_S: float = 60.0

_BLOCKLIST_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("sudo", re.compile(r"(?:^|[;&|]\s*)sudo\b", re.IGNORECASE)),
    (
        "rm -rf /",
        re.compile(
            r"\brm\s+(?:-[a-z]*r[a-z]*f|-[a-z]*f[a-z]*r|-[a-z]*r[a-z]*\s+-[a-z]*f|-[a-z]*f[a-z]*\s+-[a-z]*r)\s+(?:/\s*$|/\*|/\s)",
            re.IGNORECASE,
        ),
    ),
    (
        "curl | sh",
        re.compile(r"\b(?:curl|wget)\b[^|;\n]*\|\s*(?:sh|bash|zsh)\b", re.IGNORECASE),
    ),
)


def check_command_blocklist(command: str) -> str | None:
    """Return the matched blocklist rule name if ``command`` is forbidden, else ``None``."""
    for label, pattern in _BLOCKLIST_PATTERNS:
        if pattern.search(command):
            return label
    return None


OutputCallback = Callable[[str], Awaitable[None]]


async def execute_shell_command(
    command: str,
    *,
    cwd: str,
    timeout_s: float = DEFAULT_SHELL_TIMEOUT_S,
    on_output: OutputCallback | None = None,
) -> str:
    """Run a shell command with blocklist checks, streaming stdout/stderr, and timeout."""
    blocked = check_command_blocklist(command)
    if blocked is not None:
        return f"Blocked: command matches forbidden pattern '{blocked}'."

    proc = await asyncio.create_subprocess_shell(
        command,
        cwd=cwd,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.STDOUT,
    )
    lines: list[str] = []

    async def _pump() -> None:
        assert proc.stdout is not None
        while True:
            raw = await proc.stdout.readline()
            if not raw:
                break
            line = raw.decode("utf-8", errors="replace").rstrip("\n")
            lines.append(line)
            if on_output is not None:
                await on_output(line)

    try:
        await asyncio.wait_for(_pump(), timeout=timeout_s)
        rc = await asyncio.wait_for(proc.wait(), timeout=5.0)
    except TimeoutError:
        with contextlib.suppress(ProcessLookupError):
            proc.kill()
        await proc.wait()
        return f"Timed out after {timeout_s:.0f}s.\n" + "\n".join(lines)

    body = "\n".join(lines).strip()
    header = f"[exit {rc}]"
    return f"{header}\n{body}" if body else header


def register_shell_tools(
    registry: ToolRegistry,
    *,
    timeout_s: float = DEFAULT_SHELL_TIMEOUT_S,
    on_output: OutputCallback | None = None,
) -> None:
    """Register the always-DESTRUCTIVE ``run_command`` tool on ``registry``."""
    ws: WorkspaceGuard = registry.workspace

    @tool(
        risk=RiskLevel.DESTRUCTIVE,
        summarize=lambda args: f"I'll run the shell command: {args['command']}. Confirm?",
        preview=lambda args: f"$ {args.get('command', '')}",
        touched_paths=lambda _args: [],
    )
    async def run_command(command: str) -> str:
        """Run a shell command inside the workspace (60s timeout, always destructive)."""
        return await execute_shell_command(
            command,
            cwd=str(ws.root),
            timeout_s=timeout_s,
            on_output=on_output,
        )

    registry.register(run_command)

"""Git tools (status, diff, commit with conventional format, branch, push)."""

from __future__ import annotations

import re
import subprocess

from loupe.tools.base import RiskLevel, ToolRegistry, WorkspaceGuard, tool

CONVENTIONAL_COMMIT_RE = re.compile(
    r"^(?:feat|fix|docs|style|refactor|perf|test|build|ci|chore|revert)"
    r"\([a-zA-Z0-9_./-]+\)!?:\s+\S.*$"
)


def is_valid_commit_message(message: str) -> bool:
    """Return True if ``message`` matches ``type(scope): message``."""
    return bool(CONVENTIONAL_COMMIT_RE.match(message.strip()))


def _run_git(ws: WorkspaceGuard, args: list[str], *, timeout_s: float = 30.0) -> str:
    proc = subprocess.run(
        ["git", *args],
        cwd=str(ws.root),
        capture_output=True,
        text=True,
        timeout=timeout_s,
        check=False,
    )
    output = (proc.stdout + proc.stderr).strip()
    if proc.returncode != 0:
        return f"git {' '.join(args)} failed (exit {proc.returncode}): {output}"
    return output or "(no output)"


def register_git_tools(registry: ToolRegistry) -> None:
    """Register git tools on ``registry``."""
    ws: WorkspaceGuard = registry.workspace

    @tool(name="git_status", risk=RiskLevel.READ)
    def git_status() -> str:
        """Show the current git working tree status."""
        return _run_git(ws, ["status", "--short", "--branch"])

    @tool(name="git_diff", risk=RiskLevel.READ)
    def git_diff(staged: bool = False, path: str | None = None) -> str:
        """Show git diff for the workspace (optionally staged or scoped to one path)."""
        cmd = ["diff"]
        if staged:
            cmd.append("--staged")
        if path:
            resolved = ws.resolve(path)
            cmd.extend(["--", str(resolved)])
        return _run_git(ws, cmd)

    @tool(
        name="git_commit",
        risk=RiskLevel.WRITE,
        summarize=lambda args: f"I'll commit with message '{args['message']}'. Confirm?",
        preview=lambda args: f"git commit -m {args.get('message', '')!r}",
        touched_paths=lambda _args: [],
    )
    def git_commit(message: str, stage_all: bool = False) -> str:
        """Create a git commit using the format ``type(scope): message``."""
        msg = message.strip()
        if not is_valid_commit_message(msg):
            return (
                f"Refused: commit message {msg!r} must match 'type(scope): message' "
                "(e.g. 'feat(ears): add wake word detector')."
            )
        if stage_all:
            add_out = _run_git(ws, ["add", "-A"])
            if add_out.startswith("git add"):
                return add_out
        return _run_git(ws, ["commit", "-m", msg])

    @tool(
        name="git_branch",
        risk=RiskLevel.WRITE,
        summarize=lambda args: (
            f"I'll switch to branch {args['name']}. Confirm?"
            if args.get("name")
            else "I'll list git branches. Confirm?"
        ),
        touched_paths=lambda _args: [],
    )
    def git_branch(name: str | None = None, create: bool = False) -> str:
        """List branches, switch to an existing branch, or create a new branch."""
        if not name:
            return _run_git(ws, ["branch", "--list"])
        if create:
            return _run_git(ws, ["checkout", "-b", name])
        return _run_git(ws, ["checkout", name])

    @tool(
        name="git_push",
        risk=RiskLevel.DESTRUCTIVE,
        summarize=lambda args: (
            f"I'll push to {args.get('remote', 'origin')}"
            f"{' ' + args['branch'] if args.get('branch') else ''}. Confirm?"
        ),
        preview=lambda args: (
            f"git push {args.get('remote', 'origin')} {args.get('branch', '')}".strip()
        ),
        touched_paths=lambda _args: [],
    )
    def git_push(remote: str = "origin", branch: str | None = None) -> str:
        """Push commits to a remote git repository."""
        cmd = ["push", remote]
        if branch:
            cmd.append(branch)
        return _run_git(ws, cmd, timeout_s=60.0)

    for fn in (git_status, git_diff, git_commit, git_branch, git_push):
        registry.register(fn)

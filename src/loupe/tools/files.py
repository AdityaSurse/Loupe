"""Filesystem tools (list, read, ripgrep search, write, unified-diff patch, mkdir, move, delete)."""

from __future__ import annotations

import re
import shutil
import subprocess

from loupe.tools.base import RiskLevel, ToolRegistry, WorkspaceGuard, tool

_HUNK_RE = re.compile(r"^@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@")


def apply_unified_diff(original: str, patch: str) -> str:
    """Apply a standard unified diff ``patch`` to ``original`` text."""
    orig_lines = original.splitlines(keepends=True)
    patch_lines = patch.splitlines(keepends=True)

    # Extract hunks beginning at @@ headers.
    hunks: list[tuple[int, list[str]]] = []
    idx = 0
    while idx < len(patch_lines):
        match = _HUNK_RE.match(patch_lines[idx])
        if not match:
            idx += 1
            continue
        start_old = int(match.group(1))
        idx += 1
        body: list[str] = []
        while idx < len(patch_lines) and not _HUNK_RE.match(patch_lines[idx]):
            line = patch_lines[idx]
            if line.startswith((" ", "+", "-")):
                body.append(line)
            elif line.startswith("\\"):
                # "\ No newline at end of file"
                pass
            elif line.startswith(("diff ", "--- ", "+++ ")):
                break
            idx += 1
        hunks.append((start_old, body))

    if not hunks:
        raise ValueError("No valid unified diff hunks (@@ ... @@) found in patch.")

    result: list[str] = []
    cursor = 0

    for start_old, body in hunks:
        target_idx = max(0, start_old - 1)
        if target_idx < cursor or target_idx > len(orig_lines):
            raise ValueError(f"Patch hunk line {start_old} is out of range.")
        result.extend(orig_lines[cursor:target_idx])
        cursor = target_idx

        for line in body:
            tag = line[0]
            content = line[1:]
            if tag == " ":
                if cursor >= len(orig_lines) or orig_lines[cursor].rstrip("\r\n") != content.rstrip(
                    "\r\n"
                ):
                    raise ValueError(f"Patch context mismatch at line {cursor + 1}.")
                result.append(orig_lines[cursor])
                cursor += 1
            elif tag == "-":
                if cursor >= len(orig_lines) or orig_lines[cursor].rstrip("\r\n") != content.rstrip(
                    "\r\n"
                ):
                    raise ValueError(f"Patch removal mismatch at line {cursor + 1}.")
                cursor += 1
            elif tag == "+":
                result.append(content)

    result.extend(orig_lines[cursor:])
    return "".join(result)


def register_file_tools(registry: ToolRegistry) -> None:
    """Register all workspace-guarded file tools on ``registry``."""
    ws: WorkspaceGuard = registry.workspace

    @tool(risk=RiskLevel.READ)
    def list_dir(path: str = ".") -> str:
        """List files and folders inside a workspace directory."""
        target = ws.resolve(path)
        if not target.is_dir():
            return f"Error: not a directory: {path}"
        entries = sorted(target.iterdir(), key=lambda p: (not p.is_dir(), p.name.lower()))
        lines = [f"{entry.name}/" if entry.is_dir() else entry.name for entry in entries]
        return "\n".join(lines) if lines else "(empty directory)"

    @tool(risk=RiskLevel.READ)
    def read_file(path: str, start_line: int = 1, end_line: int | None = None) -> str:
        """Read a UTF-8 file from the workspace with line numbers."""
        target = ws.resolve(path)
        if not target.is_file():
            return f"Error: file not found: {path}"
        lines = target.read_text(encoding="utf-8", errors="replace").splitlines()
        start = max(1, start_line)
        end = len(lines) if end_line is None else min(len(lines), end_line)
        if start > len(lines) and lines:
            return f"Error: start_line {start} exceeds file length ({len(lines)} lines)."
        numbered = [f"{num:>4}: {lines[num - 1]}" for num in range(start, end + 1)]
        return "\n".join(numbered)

    @tool(risk=RiskLevel.READ)
    def search(query: str, path: str = ".", max_results: int = 50) -> str:
        """Search workspace files using ripgrep (rg)."""
        target = ws.resolve(path)
        rg = shutil.which("rg")
        if not rg:
            return "Error: ripgrep (rg) is not installed on PATH."
        proc = subprocess.run(
            [rg, "--line-number", "--no-heading", "--color", "never", query, str(target)],
            capture_output=True,
            text=True,
            timeout=15,
            check=False,
        )
        if proc.returncode == 1:
            return f"No matches for {query!r}."
        if proc.returncode not in (0, 1):
            return f"Search error: {proc.stderr.strip()}"
        lines = proc.stdout.splitlines()
        relative_lines: list[str] = []
        root_prefix = str(ws.root) + "/"
        for line in lines[:max_results]:
            relative_lines.append(line.removeprefix(root_prefix))
        if len(lines) > max_results:
            relative_lines.append(f"... ({len(lines) - max_results} more matches omitted)")
        return "\n".join(relative_lines)

    @tool(
        risk=RiskLevel.WRITE,
        summarize=lambda args: f"I'll write {args['path']}. Confirm?",
        touched_paths=lambda args: [args["path"]],
    )
    def write_file(path: str, content: str) -> str:
        """Write UTF-8 text content to a workspace file (creates parent directories)."""
        target = ws.resolve(path)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding="utf-8")
        return f"Wrote {len(content)} characters to {path}."

    @tool(
        risk=RiskLevel.WRITE,
        summarize=lambda args: f"I'll apply a patch to {args['path']}. Confirm?",
        preview=lambda args: str(args.get("diff", "")),
        touched_paths=lambda args: [args["path"]],
    )
    def apply_patch(path: str, diff: str) -> str:
        """Apply a unified diff patch to a workspace file (shows diff before confirm)."""
        target = ws.resolve(path)
        if not target.is_file():
            return f"Error: file not found: {path}"
        original = target.read_text(encoding="utf-8")
        updated = apply_unified_diff(original, diff)
        target.write_text(updated, encoding="utf-8")
        return f"Patched {path}."

    @tool(
        risk=RiskLevel.WRITE,
        summarize=lambda args: f"I'll create folder {args['path']}. Confirm?",
        touched_paths=lambda args: [],
    )
    def create_folder(path: str) -> str:
        """Create a folder inside the workspace."""
        target = ws.resolve(path)
        target.mkdir(parents=True, exist_ok=True)
        return f"Created folder {path}."

    @tool(
        risk=RiskLevel.WRITE,
        summarize=lambda args: f"I'll move {args['src']} to {args['dst']}. Confirm?",
        touched_paths=lambda args: [args["src"], args["dst"]],
    )
    def move(src: str, dst: str) -> str:
        """Move or rename a file or folder within the workspace."""
        src_path = ws.resolve(src)
        dst_path = ws.resolve(dst)
        if not src_path.exists():
            return f"Error: source not found: {src}"
        dst_path.parent.mkdir(parents=True, exist_ok=True)
        shutil.move(str(src_path), str(dst_path))
        return f"Moved {src} to {dst}."

    @tool(
        risk=RiskLevel.DESTRUCTIVE,
        summarize=lambda args: f"I'll delete {args['path']}. Confirm?",
        touched_paths=lambda args: [args["path"]],
    )
    def delete(path: str) -> str:
        """Delete a file or directory inside the workspace."""
        target = ws.resolve(path)
        if target == ws.root:
            return "Refused: cannot delete the workspace root directory."
        if not target.exists():
            return f"Error: path not found: {path}"
        if target.is_dir() and not target.is_symlink():
            shutil.rmtree(target)
        else:
            target.unlink()
        return f"Deleted {path}."

    for fn in (list_dir, read_file, search, write_file, apply_patch, create_folder, move, delete):
        registry.register(fn)

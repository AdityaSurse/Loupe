"""@tool decorator, risk levels, confirmation gate, workspace guard, undo, and audit log."""

from __future__ import annotations

import asyncio
import inspect
import json
import re
import shutil
import time
import types
import uuid
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime
from enum import StrEnum
from pathlib import Path
from typing import Any, Literal, Union, get_args, get_origin, get_type_hints

from loupe.brain.agent import ToolSpec
from loupe.brain.providers import ToolSchema
from loupe.events import Event, EventBus, EventType
from loupe.events import bus as default_bus
from loupe.log import get_logger

logger = get_logger(__name__)

DEFAULT_AUDIT_DIR: Path = Path.home() / ".loupe" / "logs"
DEFAULT_CONFIRM_TIMEOUT_S: float = 15.0

CONFIRM_PHRASES: frozenset[str] = frozenset({"confirm", "yes do it"})
DENY_PHRASES: frozenset[str] = frozenset({"cancel", "no", "stop", "never mind", "nevermind"})
UNDO_PHRASES: frozenset[str] = frozenset({"undo", "undo that"})
REDO_PHRASES: frozenset[str] = frozenset({"redo", "redo that"})

_PUNCT_RE = re.compile(r"[^\w\s']+")


class RiskLevel(StrEnum):
    """Safety classification controlling whether a tool requires spoken confirmation."""

    READ = "read"
    WRITE = "write"
    DESTRUCTIVE = "destructive"


class WorkspaceViolationError(PermissionError):
    """Raised when a tool attempts to access a path outside the opened workspace root."""


class ConfirmationDeniedError(PermissionError):
    """Raised when a WRITE or DESTRUCTIVE action is denied, cancelled, or times out."""


def _normalize_phrase(text: str) -> str:
    return " ".join(_PUNCT_RE.sub(" ", text).lower().split())


def parse_confirmation(text: str) -> bool | None:
    """Parse a spoken confirmation reply.

    Returns ``True`` only for ``"confirm"`` or ``"yes, do it"``; ``False`` for
    ``"cancel"``, ``"no"``, or ``"stop"``; and ``None`` for anything ambiguous
    (callers treat ``None`` as cancel / fail closed).
    """
    normalized = _normalize_phrase(text)
    if normalized in CONFIRM_PHRASES:
        return True
    if normalized in DENY_PHRASES:
        return False
    return None


def is_undo_phrase(text: str) -> bool:
    """Return True if spoken text asks Loupe to undo the last write."""
    return _normalize_phrase(text) in UNDO_PHRASES


def is_redo_phrase(text: str) -> bool:
    """Return True if spoken text asks Loupe to redo the last undone write."""
    return _normalize_phrase(text) in REDO_PHRASES


def _python_type_to_json_schema(annotation: Any) -> dict[str, Any]:
    if annotation is inspect.Parameter.empty or annotation is Any:
        return {"type": "string"}

    origin = get_origin(annotation)
    args = get_args(annotation)

    if origin is Literal:
        return {"enum": list(args)}

    if origin in (Union, types.UnionType):
        non_none = [arg for arg in args if arg is not type(None)]
        if len(non_none) == 1:
            return _python_type_to_json_schema(non_none[0])
        return {"anyOf": [_python_type_to_json_schema(arg) for arg in non_none]}

    if origin in (list, tuple, set, frozenset):
        item_schema = _python_type_to_json_schema(args[0]) if args else {"type": "string"}
        return {"type": "array", "items": item_schema}

    if origin is dict:
        val_schema = _python_type_to_json_schema(args[1]) if len(args) >= 2 else {}
        return {"type": "object", "additionalProperties": val_schema or True}

    if annotation is bool:
        return {"type": "boolean"}
    if annotation is int:
        return {"type": "integer"}
    if annotation is float:
        return {"type": "number"}
    if annotation in (str, Path):
        return {"type": "string"}

    return {"type": "string"}


def _build_tool_schema(
    fn: Callable[..., Any],
    *,
    name: str,
    description: str,
) -> ToolSchema:
    sig = inspect.signature(fn)
    try:
        hints = get_type_hints(fn)
    except Exception:
        hints = {}

    properties: dict[str, Any] = {}
    required: list[str] = []

    for param_name, param in sig.parameters.items():
        if param_name in ("self", "cls"):
            continue
        if param.kind in (inspect.Parameter.VAR_POSITIONAL, inspect.Parameter.VAR_KEYWORD):
            continue
        annotation = hints.get(param_name, param.annotation)
        properties[param_name] = _python_type_to_json_schema(annotation)
        if param.default is inspect.Parameter.empty:
            required.append(param_name)

    parameters: dict[str, Any] = {
        "type": "object",
        "properties": properties,
    }
    if required:
        parameters["required"] = required

    return ToolSchema(name=name, description=description, parameters=parameters)


def _default_summary(name: str, risk: RiskLevel, arguments: dict[str, Any]) -> str:
    verb = "run" if risk == RiskLevel.WRITE else "execute destructive action"
    target = arguments.get("path") or arguments.get("command") or arguments.get("target")
    if target:
        return f"I'll {verb} {name} on {target}. Confirm?"
    return f"I'll {verb} {name}. Confirm?"


SummaryFn = Callable[[dict[str, Any]], str]
PreviewFn = Callable[[dict[str, Any]], str]
PathsFn = Callable[[dict[str, Any]], list[str | Path]]


@dataclass(frozen=True, slots=True)
class ToolDefinition:
    """Metadata and callable backing a ``@tool``-decorated Python function."""

    name: str
    description: str
    risk: RiskLevel
    schema: ToolSchema
    fn: Callable[..., Any]
    summarize: SummaryFn | None = None
    preview: PreviewFn | None = None
    touched_paths: PathsFn | None = None

    def format_summary(self, arguments: dict[str, Any]) -> str:
        """Return a short one-line spoken confirmation prompt for this call."""
        if self.summarize is not None:
            return self.summarize(arguments)
        return _default_summary(self.name, self.risk, arguments)

    def format_preview(self, arguments: dict[str, Any]) -> str | None:
        """Return optional screen-only preview (e.g. a unified diff) before confirm."""
        if self.preview is not None:
            return self.preview(arguments)
        return None

    async def invoke(self, arguments: dict[str, Any]) -> str:
        """Execute the wrapped sync or async function and stringify the result."""
        result = self.fn(**arguments)
        if inspect.isawaitable(result):
            result = await result
        if isinstance(result, str):
            return result
        return json.dumps(result, default=str)


def tool(
    fn: Callable[..., Any] | None = None,
    *,
    name: str | None = None,
    description: str | None = None,
    risk: RiskLevel = RiskLevel.READ,
    summarize: SummaryFn | None = None,
    preview: PreviewFn | None = None,
    touched_paths: PathsFn | None = None,
) -> Any:
    """Decorate a typed Python function so the LLM can call it with safety metadata."""

    def _decorate(func: Callable[..., Any]) -> Callable[..., Any]:
        tool_name = name or func.__name__
        doc = inspect.getdoc(func) or f"Run {tool_name}."
        first_line = description or doc.splitlines()[0].strip()
        schema = _build_tool_schema(func, name=tool_name, description=first_line)
        defn = ToolDefinition(
            name=tool_name,
            description=first_line,
            risk=risk,
            schema=schema,
            fn=func,
            summarize=summarize,
            preview=preview,
            touched_paths=touched_paths,
        )
        func.__loupe_tool__ = defn  # type: ignore[attr-defined]
        return func

    if fn is not None:
        return _decorate(fn)
    return _decorate


def get_tool_definition(func: Callable[..., Any]) -> ToolDefinition:
    """Extract the ``ToolDefinition`` attached by ``@tool``."""
    defn = getattr(func, "__loupe_tool__", None)
    if not isinstance(defn, ToolDefinition):
        raise ValueError(f"{func!r} is not decorated with @tool")
    return defn


class WorkspaceGuard:
    """Restricts every file access to the opened workspace root directory."""

    def __init__(self, root: str | Path) -> None:
        self.root: Path = Path(root).expanduser().resolve()

    def set_root(self, root: str | Path) -> Path:
        """Switch the active workspace root directory."""
        resolved = Path(root).expanduser().resolve()
        if not resolved.is_dir():
            raise FileNotFoundError(f"Workspace directory not found: {resolved}")
        self.root = resolved
        return resolved

    def resolve(self, raw_path: str | Path) -> Path:
        """Resolve ``raw_path`` and refuse anything escaping ``self.root``."""
        candidate = Path(raw_path).expanduser()
        target = (
            candidate.resolve() if candidate.is_absolute() else (self.root / candidate).resolve()
        )
        if not target.is_relative_to(self.root):
            raise WorkspaceViolationError(
                f"Refused path outside workspace ({self.root}): {raw_path}"
            )
        return target

    def check_arguments(self, arguments: dict[str, Any]) -> None:
        """Validate common path-bearing arguments inside a tool call."""
        for key, value in arguments.items():
            if key in ("path", "file", "file_path", "target", "src", "dst", "dest"):
                if isinstance(value, (str, Path)):
                    self.resolve(value)
            elif key == "paths" and isinstance(value, list):
                for item in value:
                    if isinstance(item, (str, Path)):
                        self.resolve(item)


@dataclass(frozen=True, slots=True)
class FileBackup:
    """Captured pre-write state for a single file."""

    path: Path
    existed: bool
    backup_path: Path | None


@dataclass(frozen=True, slots=True)
class UndoSnapshot:
    """Group of file backups captured immediately before a WRITE tool executes."""

    id: str
    tool_name: str
    backups: tuple[FileBackup, ...]


class UndoManager:
    """Snapshots files before WRITE calls so ``"undo that"`` and ``"redo that"`` restore them."""

    def __init__(self, snapshot_dir: str | Path | None = None) -> None:
        self._base_dir = (
            Path(snapshot_dir).expanduser()
            if snapshot_dir is not None
            else Path.home() / ".loupe" / "undo"
        )
        self._stack: list[UndoSnapshot] = []
        self._redo_stack: list[UndoSnapshot] = []

    @property
    def depth(self) -> int:
        """Number of available undo snapshots."""
        return len(self._stack)

    @property
    def redo_depth(self) -> int:
        """Number of available redo snapshots."""
        return len(self._redo_stack)

    @property
    def last_snapshot(self) -> UndoSnapshot | None:
        """Most recent undo snapshot, if any."""
        return self._stack[-1] if self._stack else None

    def _capture(self, tool_name: str, paths: list[Path], *, prefix: str = "") -> UndoSnapshot:
        snap_id = f"{prefix}{int(time.time())}_{uuid.uuid4().hex[:8]}"
        snap_dir = self._base_dir / snap_id
        backups: list[FileBackup] = []

        for idx, raw_path in enumerate(paths):
            path = Path(raw_path).resolve()
            if path.is_file():
                snap_dir.mkdir(parents=True, exist_ok=True)
                backup_path = snap_dir / f"{idx}_{path.name}"
                shutil.copy2(path, backup_path)
                backups.append(FileBackup(path=path, existed=True, backup_path=backup_path))
            else:
                backups.append(FileBackup(path=path, existed=False, backup_path=None))

        return UndoSnapshot(id=snap_id, tool_name=tool_name, backups=tuple(backups))

    def _restore(self, snapshot: UndoSnapshot) -> None:
        for backup in snapshot.backups:
            if backup.existed and backup.backup_path is not None and backup.backup_path.is_file():
                backup.path.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(backup.backup_path, backup.path)
            elif (
                not backup.existed
                and backup.path.exists()
                and (backup.path.is_file() or backup.path.is_symlink())
            ):
                backup.path.unlink()
        snap_dir = self._base_dir / snapshot.id
        if snap_dir.is_dir():
            shutil.rmtree(snap_dir, ignore_errors=True)

    def snapshot(self, tool_name: str, paths: list[Path]) -> UndoSnapshot | None:
        """Save current contents (or non-existence) of ``paths`` before mutation."""
        if not paths:
            return None
        snapshot = self._capture(tool_name, paths)
        self._stack.append(snapshot)
        self._redo_stack.clear()
        return snapshot

    def undo_last(self) -> UndoSnapshot | None:
        """Restore files from the most recent snapshot and push current state to redo."""
        if not self._stack:
            return None
        snapshot = self._stack.pop()
        redo_paths = [backup.path for backup in snapshot.backups]
        redo_snapshot = self._capture(snapshot.tool_name, redo_paths, prefix="redo_")
        self._restore(snapshot)
        self._redo_stack.append(redo_snapshot)
        return snapshot

    def redo_last(self) -> UndoSnapshot | None:
        """Re-apply the most recently undone snapshot and push prior state back to undo."""
        if not self._redo_stack:
            return None
        redo_snapshot = self._redo_stack.pop()
        undo_paths = [backup.path for backup in redo_snapshot.backups]
        undo_snapshot = self._capture(redo_snapshot.tool_name, undo_paths)
        self._restore(redo_snapshot)
        self._stack.append(undo_snapshot)
        return redo_snapshot


class AuditLog:
    """Append-only JSONL audit trail of every tool call under ``~/.loupe/logs/``."""

    def __init__(self, log_dir: str | Path | None = None) -> None:
        self.log_dir = Path(log_dir).expanduser() if log_dir is not None else DEFAULT_AUDIT_DIR

    def _log_file(self) -> Path:
        date_str = datetime.now(tz=UTC).strftime("%Y-%m-%d")
        return self.log_dir / f"audit-{date_str}.jsonl"

    def record(
        self,
        *,
        tool_name: str,
        risk: RiskLevel,
        arguments: dict[str, Any],
        status: str,
        summary: str = "",
        detail: str = "",
    ) -> Path:
        """Append one structured tool-call entry and return the log file path."""
        self.log_dir.mkdir(parents=True, exist_ok=True)
        path = self._log_file()
        entry = {
            "timestamp": datetime.now(tz=UTC).isoformat(),
            "tool": tool_name,
            "risk": risk.value,
            "arguments": arguments,
            "status": status,
            "summary": summary,
            "detail": detail[:500],
        }
        with path.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(entry, default=str) + "\n")
        return path


SpeakPromptFn = Callable[[str], Awaitable[Any]]


class ConfirmationGate:
    """Pauses WRITE/DESTRUCTIVE calls for an explicit spoken ``"confirm"`` or ``"yes, do it"``."""

    def __init__(
        self,
        *,
        bus: EventBus | None = default_bus,
        speak: SpeakPromptFn | None = None,
        timeout_s: float = DEFAULT_CONFIRM_TIMEOUT_S,
    ) -> None:
        self.bus = bus
        self._speak = speak
        self.timeout_s = timeout_s
        self._pending: asyncio.Future[str] | None = None

    @property
    def is_waiting(self) -> bool:
        """Whether a confirmation prompt is currently waiting for a user reply."""
        return self._pending is not None and not self._pending.done()

    def submit_reply(self, text: str) -> bool:
        """Deliver a spoken reply to the active confirmation prompt."""
        if self._pending is None or self._pending.done():
            return False
        self._pending.set_result(text)
        return True

    async def _on_transcript(self, event: Event) -> None:
        text = str(event.payload.get("text", "")).strip()
        if text:
            self.submit_reply(text)

    async def request(
        self,
        tool_name: str,
        risk: RiskLevel,
        summary: str,
        *,
        preview: str | None = None,
    ) -> tuple[bool, str]:
        """Speak ``summary`` and wait for confirmation.

        Returns ``(approved, status)`` where ``status`` is one of
        ``"confirmed"``, ``"denied"``, or ``"timeout"``.
        """
        loop = asyncio.get_running_loop()
        future: asyncio.Future[str] = loop.create_future()
        self._pending = future

        if self.bus is not None:
            self.bus.subscribe(EventType.TRANSCRIPT, self._on_transcript)
            payload: dict[str, Any] = {
                "tool": tool_name,
                "risk": risk.value,
                "summary": summary,
            }
            if preview:
                payload["preview"] = preview
            await self.bus.emit(
                EventType.CONFIRM_REQUEST,
                source="tools.safety",
                **payload,
            )

        try:
            if self._speak is not None:
                await self._speak(summary)
            reply_text = await asyncio.wait_for(future, timeout=self.timeout_s)
        except TimeoutError:
            return False, "timeout"
        finally:
            if self.bus is not None:
                self.bus.unsubscribe(EventType.TRANSCRIPT, self._on_transcript)
            if self._pending is future:
                self._pending = None

        decision = parse_confirmation(reply_text)
        if decision is True:
            return True, "confirmed"
        return False, "denied"


@dataclass(slots=True)
class ToolRegistry:
    """Executes ``@tool`` functions with workspace guarding, confirmation, undo, and auditing."""

    workspace: WorkspaceGuard
    gate: ConfirmationGate = field(default_factory=ConfirmationGate)
    undo: UndoManager = field(default_factory=UndoManager)
    audit: AuditLog = field(default_factory=AuditLog)
    _tools: dict[str, ToolDefinition] = field(default_factory=dict)

    def register(self, func: Callable[..., Any]) -> ToolDefinition:
        """Register a ``@tool``-decorated function."""
        defn = get_tool_definition(func)
        self._tools[defn.name] = defn
        return defn

    def get(self, name: str) -> ToolDefinition | None:
        return self._tools.get(name)

    def _collect_paths(self, defn: ToolDefinition, arguments: dict[str, Any]) -> list[Path]:
        if defn.touched_paths is not None:
            return [self.workspace.resolve(p) for p in defn.touched_paths(arguments)]
        paths: list[Path] = []
        for key in ("path", "file", "file_path", "target"):
            value = arguments.get(key)
            if isinstance(value, (str, Path)):
                paths.append(self.workspace.resolve(value))
        raw_list = arguments.get("paths")
        if isinstance(raw_list, list):
            for item in raw_list:
                if isinstance(item, (str, Path)):
                    paths.append(self.workspace.resolve(item))
        return paths

    async def execute(self, name: str, arguments: dict[str, Any]) -> str:
        """Validate, confirm (if needed), snapshot (if WRITE), run, and audit one tool call."""
        defn = self._tools.get(name)
        if defn is None:
            msg = f"Error: unknown tool '{name}'."
            self.audit.record(
                tool_name=name,
                risk=RiskLevel.READ,
                arguments=arguments,
                status="error",
                detail=msg,
            )
            return msg

        summary = defn.format_summary(arguments)

        # 1. Enforce workspace root before anything else (even before prompting).
        try:
            self.workspace.check_arguments(arguments)
            paths = self._collect_paths(defn, arguments)
        except WorkspaceViolationError as exc:
            msg = str(exc)
            self.audit.record(
                tool_name=name,
                risk=defn.risk,
                arguments=arguments,
                status="refused",
                summary=summary,
                detail=msg,
            )
            return f"Refused: {msg}"

        # 2. Pause WRITE / DESTRUCTIVE actions for spoken confirmation.
        status = "allowed"
        if defn.risk in (RiskLevel.WRITE, RiskLevel.DESTRUCTIVE):
            preview_text = defn.format_preview(arguments)
            approved, status = await self.gate.request(
                name,
                defn.risk,
                summary,
                preview=preview_text,
            )
            if not approved:
                self.audit.record(
                    tool_name=name,
                    risk=defn.risk,
                    arguments=arguments,
                    status=status,
                    summary=summary,
                    detail="Cancelled before execution.",
                )
                if status == "timeout":
                    return f"Cancelled: confirmation timed out for {name}."
                return f"Cancelled: user did not confirm {name}."

        # 3. Snapshot files before any WRITE so "undo that" restores them.
        if defn.risk == RiskLevel.WRITE and paths:
            self.undo.snapshot(name, paths)

        # 4. Execute tool and audit outcome.
        try:
            result = await defn.invoke(arguments)
        except Exception as exc:
            msg = f"Error executing {name}: {exc}"
            self.audit.record(
                tool_name=name,
                risk=defn.risk,
                arguments=arguments,
                status="error",
                summary=summary,
                detail=msg,
            )
            return msg

        self.audit.record(
            tool_name=name,
            risk=defn.risk,
            arguments=arguments,
            status="executed" if status == "allowed" else f"{status}:executed",
            summary=summary,
            detail=result,
        )
        return result

    def to_agent_tools(self) -> dict[str, ToolSpec]:
        """Expose all registered tools in the format accepted by ``loupe.brain.Agent``."""
        specs: dict[str, ToolSpec] = {}
        for name, defn in self._tools.items():

            def _make_handler(tool_name: str) -> Callable[[dict[str, Any]], Awaitable[str]]:
                async def _handler(args: dict[str, Any]) -> str:
                    return await self.execute(tool_name, args)

                return _handler

            specs[name] = ToolSpec(schema=defn.schema, handler=_make_handler(name))
        return specs

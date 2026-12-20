"""SQLite persistent memory, LOUPE.md project notes, session recall, and history compaction."""

from __future__ import annotations

import json
import re
import sqlite3
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

DEFAULT_DB_PATH: Path = Path.home() / ".loupe" / "loupe.db"
PROJECT_NOTES_FILENAME: str = "LOUPE.md"
DEFAULT_KEEP_LAST: int = 10

_PUNCT_RE = re.compile(r"[^\w\s']+")
_REMEMBER_RE = re.compile(
    r"^(?:(?:hey|ok|okay|loupe|please)[,\s]+)*remember\s+that\s+(.+)$",
    re.IGNORECASE,
)


def _normalize(text: str) -> str:
    return " ".join(_PUNCT_RE.sub(" ", text).lower().split())


def parse_remember_command(text: str) -> str | None:
    """Extract the note body from ``"remember that <note>"``."""
    match = _REMEMBER_RE.match(text.strip())
    if not match:
        return None
    note = match.group(1).strip().rstrip(".")
    return note or None


def is_yesterday_summary_phrase(text: str) -> bool:
    """Return True if the user asks what happened in the previous session."""
    norm = _normalize(text)
    return norm in (
        "what did we do yesterday",
        "what did i do yesterday",
        "summarize last session",
        "summarise last session",
        "summary of last session",
    )


def is_continue_session_phrase(text: str) -> bool:
    """Return True if the user asks to resume the previous session."""
    norm = _normalize(text)
    return norm in (
        "continue where we left off",
        "pick up where we left off",
        "resume last session",
        "load last session",
    )


def load_project_notes(workspace_root: str | Path) -> str:
    """Read ``LOUPE.md`` from ``workspace_root`` if it exists (returns empty string otherwise)."""
    path = Path(workspace_root) / PROJECT_NOTES_FILENAME
    if not path.is_file():
        return ""
    return path.read_text(encoding="utf-8").strip()


def append_project_note(workspace_root: str | Path, note: str) -> Path:
    """Append a single bulleted note to ``LOUPE.md`` inside ``workspace_root``."""
    root = Path(workspace_root)
    root.mkdir(parents=True, exist_ok=True)
    path = root / PROJECT_NOTES_FILENAME
    cleaned = note.strip()
    stamp = datetime.now(tz=UTC).strftime("%Y-%m-%d")
    if not path.is_file():
        content = f"# LOUPE.md\n\n## Remembered Notes\n\n- [{stamp}] {cleaned}\n"
        path.write_text(content, encoding="utf-8")
    else:
        existing = path.read_text(encoding="utf-8")
        sep = "" if existing.endswith("\n") else "\n"
        with path.open("a", encoding="utf-8") as handle:
            handle.write(f"{sep}- [{stamp}] {cleaned}\n")
    return path


SummarizerFn = Callable[[list[dict[str, Any]]], str]


def _default_summarize_turns(turns: list[dict[str, Any]]) -> str:
    lines: list[str] = []
    for msg in turns:
        role = str(msg.get("role", "unknown"))
        content = " ".join(str(msg.get("content", "")).split())
        if not content:
            continue
        if len(content) > 120:
            content = content[:117] + "..."
        lines.append(f"- {role}: {content}")
    if not lines:
        return "Earlier conversation had no text turns."
    return "Earlier conversation summary:\n" + "\n".join(lines[-12:])


def compact_history(
    messages: list[dict[str, Any]],
    *,
    keep_last: int = DEFAULT_KEEP_LAST,
    summarizer: SummarizerFn | None = None,
) -> list[dict[str, Any]]:
    """Keep the last ``keep_last`` messages verbatim and summarize older turns."""
    if len(messages) <= keep_last:
        return list(messages)
    older = messages[:-keep_last]
    recent = messages[-keep_last:]
    summary_text = (summarizer or _default_summarize_turns)(older)
    return [{"role": "system", "content": summary_text}, *recent]


@dataclass(frozen=True, slots=True)
class SessionRecord:
    id: int
    project: str
    workspace: str
    started_at: str
    ended_at: str | None
    summary: str


@dataclass(frozen=True, slots=True)
class MessageRecord:
    id: int
    session_id: int
    role: str
    content: str
    created_at: str


@dataclass(frozen=True, slots=True)
class ToolCallRecord:
    id: int
    session_id: int
    tool_name: str
    arguments: dict[str, Any]
    result: str
    status: str
    created_at: str


@dataclass(frozen=True, slots=True)
class FileTouchRecord:
    id: int
    session_id: int
    path: str
    action: str
    created_at: str


@dataclass(frozen=True, slots=True)
class SessionSummary:
    """Compact spoken & detailed view of a stored session."""

    session: SessionRecord
    say: str
    show: str
    messages: tuple[MessageRecord, ...]
    tool_calls: tuple[ToolCallRecord, ...]
    files_touched: tuple[FileTouchRecord, ...]


_SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS sessions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    project TEXT NOT NULL,
    workspace TEXT NOT NULL,
    started_at TEXT NOT NULL,
    ended_at TEXT,
    summary TEXT NOT NULL DEFAULT ''
);

CREATE TABLE IF NOT EXISTS messages (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    session_id INTEGER NOT NULL REFERENCES sessions(id) ON DELETE CASCADE,
    role TEXT NOT NULL,
    content TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS tool_calls (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    session_id INTEGER NOT NULL REFERENCES sessions(id) ON DELETE CASCADE,
    tool_name TEXT NOT NULL,
    arguments_json TEXT NOT NULL,
    result TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL DEFAULT 'executed',
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS files_touched (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    session_id INTEGER NOT NULL REFERENCES sessions(id) ON DELETE CASCADE,
    path TEXT NOT NULL,
    action TEXT NOT NULL,
    created_at TEXT NOT NULL
);
"""


def _utc_now() -> str:
    return datetime.now(tz=UTC).isoformat()


class MemoryStore:
    """SQLite-backed store in ``~/.loupe/loupe.db`` tracking sessions, messages, tools, files."""

    def __init__(self, db_path: str | Path | None = None) -> None:
        self.db_path = Path(db_path).expanduser() if db_path is not None else DEFAULT_DB_PATH
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(str(self.db_path), check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._conn.execute("PRAGMA foreign_keys = ON")
        self._conn.executescript(_SCHEMA_SQL)
        self._conn.commit()

    def close(self) -> None:
        self._conn.close()

    def __enter__(self) -> MemoryStore:
        return self

    def __exit__(self, *_exc: object) -> None:
        self.close()

    def start_session(self, workspace: str | Path, *, project: str | None = None) -> int:
        ws = Path(workspace).expanduser()
        proj = project or ws.name or "default"
        cur = self._conn.execute(
            "INSERT INTO sessions (project, workspace, started_at) VALUES (?, ?, ?)",
            (proj, str(ws), _utc_now()),
        )
        self._conn.commit()
        assert cur.lastrowid is not None
        return int(cur.lastrowid)

    def end_session(self, session_id: int, *, summary: str = "") -> None:
        self._conn.execute(
            "UPDATE sessions SET ended_at = ?, summary = ? WHERE id = ?",
            (_utc_now(), summary, session_id),
        )
        self._conn.commit()

    def add_message(self, session_id: int, role: str, content: str) -> int:
        cur = self._conn.execute(
            "INSERT INTO messages (session_id, role, content, created_at) VALUES (?, ?, ?, ?)",
            (session_id, role, content, _utc_now()),
        )
        self._conn.commit()
        assert cur.lastrowid is not None
        return int(cur.lastrowid)

    def record_tool_call(
        self,
        session_id: int,
        tool_name: str,
        arguments: dict[str, Any],
        *,
        result: str = "",
        status: str = "executed",
    ) -> int:
        cur = self._conn.execute(
            "INSERT INTO tool_calls "
            "(session_id, tool_name, arguments_json, result, status, created_at) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            (session_id, tool_name, json.dumps(arguments, default=str), result, status, _utc_now()),
        )
        self._conn.commit()
        assert cur.lastrowid is not None
        return int(cur.lastrowid)

    def record_file_touch(self, session_id: int, path: str | Path, action: str = "write") -> int:
        cur = self._conn.execute(
            "INSERT INTO files_touched (session_id, path, action, created_at) VALUES (?, ?, ?, ?)",
            (session_id, str(path), action, _utc_now()),
        )
        self._conn.commit()
        assert cur.lastrowid is not None
        return int(cur.lastrowid)

    def list_sessions(self, *, limit: int = 50) -> list[SessionRecord]:
        """Return recent stored sessions ordered newest first."""
        rows = self._conn.execute(
            "SELECT * FROM sessions ORDER BY id DESC LIMIT ?",
            (max(1, limit),),
        ).fetchall()
        return [
            SessionRecord(
                id=int(r["id"]),
                project=str(r["project"]),
                workspace=str(r["workspace"]),
                started_at=str(r["started_at"]),
                ended_at=str(r["ended_at"]) if r["ended_at"] is not None else None,
                summary=str(r["summary"]),
            )
            for r in rows
        ]

    def get_last_session(
        self,
        *,
        exclude_session_id: int | None = None,
        project: str | None = None,
    ) -> SessionRecord | None:
        clauses: list[str] = []
        params: list[Any] = []
        if exclude_session_id is not None:
            clauses.append("id != ?")
            params.append(exclude_session_id)
        if project is not None:
            clauses.append("project = ?")
            params.append(project)
        where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        row = self._conn.execute(
            f"SELECT * FROM sessions {where} ORDER BY id DESC LIMIT 1",
            tuple(params),
        ).fetchone()
        if row is None:
            return None
        return SessionRecord(
            id=int(row["id"]),
            project=str(row["project"]),
            workspace=str(row["workspace"]),
            started_at=str(row["started_at"]),
            ended_at=str(row["ended_at"]) if row["ended_at"] is not None else None,
            summary=str(row["summary"]),
        )

    def get_session_messages(self, session_id: int) -> list[MessageRecord]:
        rows = self._conn.execute(
            "SELECT * FROM messages WHERE session_id = ? ORDER BY id ASC",
            (session_id,),
        ).fetchall()
        return [
            MessageRecord(
                id=int(r["id"]),
                session_id=int(r["session_id"]),
                role=str(r["role"]),
                content=str(r["content"]),
                created_at=str(r["created_at"]),
            )
            for r in rows
        ]

    def get_session_tool_calls(self, session_id: int) -> list[ToolCallRecord]:
        rows = self._conn.execute(
            "SELECT * FROM tool_calls WHERE session_id = ? ORDER BY id ASC",
            (session_id,),
        ).fetchall()
        return [
            ToolCallRecord(
                id=int(r["id"]),
                session_id=int(r["session_id"]),
                tool_name=str(r["tool_name"]),
                arguments=json.loads(str(r["arguments_json"])),
                result=str(r["result"]),
                status=str(r["status"]),
                created_at=str(r["created_at"]),
            )
            for r in rows
        ]

    def get_session_files(self, session_id: int) -> list[FileTouchRecord]:
        rows = self._conn.execute(
            "SELECT * FROM files_touched WHERE session_id = ? ORDER BY id ASC",
            (session_id,),
        ).fetchall()
        return [
            FileTouchRecord(
                id=int(r["id"]),
                session_id=int(r["session_id"]),
                path=str(r["path"]),
                action=str(r["action"]),
                created_at=str(r["created_at"]),
            )
            for r in rows
        ]

    def summarize_last_session(
        self,
        *,
        exclude_session_id: int | None = None,
        project: str | None = None,
    ) -> SessionSummary | None:
        """Build a short spoken and detailed screen summary of the last stored session."""
        session = self.get_last_session(exclude_session_id=exclude_session_id, project=project)
        if session is None:
            return None
        messages = self.get_session_messages(session.id)
        tool_calls = self.get_session_tool_calls(session.id)
        files = self.get_session_files(session.id)
        unique_files = list(dict.fromkeys(Path(f.path).name for f in files))

        if session.summary:
            say = session.summary
        elif unique_files:
            file_list = ", ".join(unique_files[:3])
            say = (
                f"In {session.project}, we had {len(messages)} messages, "
                f"ran {len(tool_calls)} tools, and touched {file_list}."
            )
        else:
            say = (
                f"In {session.project}, we had {len(messages)} messages "
                f"and ran {len(tool_calls)} tools."
            )

        show_lines = [
            f"Session #{session.id} ({session.project}) — {session.started_at}",
            f"Messages: {len(messages)} | Tool calls: {len(tool_calls)} | Files: {len(files)}",
        ]
        if unique_files:
            show_lines.append("Files touched: " + ", ".join(unique_files))
        if messages:
            show_lines.append("Last messages:")
            for msg in messages[-5:]:
                show_lines.append(f"- {msg.role}: {msg.content}")

        return SessionSummary(
            session=session,
            say=say,
            show="\n".join(show_lines),
            messages=tuple(messages),
            tool_calls=tuple(tool_calls),
            files_touched=tuple(files),
        )

    def load_context_for_resume(
        self,
        *,
        exclude_session_id: int | None = None,
        project: str | None = None,
        keep_last: int = DEFAULT_KEEP_LAST,
    ) -> tuple[SessionRecord, list[dict[str, Any]]] | None:
        """Reload the last session's messages (compacted to keep the last ``keep_last``)."""
        session = self.get_last_session(exclude_session_id=exclude_session_id, project=project)
        if session is None:
            return None
        messages = [
            {"role": msg.role, "content": msg.content}
            for msg in self.get_session_messages(session.id)
        ]
        return session, compact_history(messages, keep_last=keep_last)

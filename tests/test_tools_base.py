"""Tests for loupe.tools.base (schema generation, confirmation gate, workspace guard, undo)."""

from __future__ import annotations

import asyncio
import json
from collections.abc import AsyncIterator
from pathlib import Path
from typing import Literal

import pytest

from loupe.brain import Agent, ChatMessage, StreamChunk, ToolCall, ToolSchema
from loupe.events import Event, EventBus, EventType
from loupe.tools import (
    AuditLog,
    ConfirmationGate,
    RiskLevel,
    ToolRegistry,
    UndoManager,
    WorkspaceGuard,
    WorkspaceViolationError,
    get_tool_definition,
    is_undo_phrase,
    parse_confirmation,
    tool,
)


class _OneToolProvider:
    name = "fake"
    model = "fake"

    def __init__(self, call: ToolCall) -> None:
        self._step = 0
        self._call = call

    async def stream(
        self,
        messages: list[ChatMessage],
        *,
        tools: list[ToolSchema] | None = None,
    ) -> AsyncIterator[StreamChunk]:
        self._step += 1
        if self._step == 1:
            yield StreamChunk(tool_calls=(self._call,), done=True)
        else:
            last = messages[-1]["content"]
            yield StreamChunk(
                text=json.dumps({"say": last, "show": last}),
                done=True,
            )


def _read_audit_entries(log_dir: Path) -> list[dict[str, object]]:
    files = list(log_dir.glob("audit-*.jsonl"))
    assert len(files) == 1
    return [json.loads(line) for line in files[0].read_text(encoding="utf-8").splitlines()]


def test_tool_decorator_builds_json_schema() -> None:
    @tool(risk=RiskLevel.READ)
    def search_files(
        query: str,
        limit: int = 10,
        mode: Literal["exact", "fuzzy"] = "exact",
        paths: list[str] | None = None,
        case_sensitive: bool = False,
    ) -> str:
        """Search files inside the workspace."""
        return query

    defn = get_tool_definition(search_files)
    assert defn.name == "search_files"
    assert defn.description == "Search files inside the workspace."
    assert defn.risk == RiskLevel.READ
    params = defn.schema.parameters
    assert params["required"] == ["query"]
    assert params["properties"]["query"] == {"type": "string"}
    assert params["properties"]["limit"] == {"type": "integer"}
    assert params["properties"]["mode"] == {"enum": ["exact", "fuzzy"]}
    assert params["properties"]["paths"] == {"type": "array", "items": {"type": "string"}}
    assert params["properties"]["case_sensitive"] == {"type": "boolean"}


def test_parse_confirmation_and_undo_phrases() -> None:
    assert parse_confirmation("confirm") is True
    assert parse_confirmation("Confirm.") is True
    assert parse_confirmation("Yes, do it!") is True
    assert parse_confirmation("cancel") is False
    assert parse_confirmation("No.") is False
    assert parse_confirmation("maybe later") is None

    assert is_undo_phrase("undo that") is True
    assert is_undo_phrase("Undo.") is True
    assert is_undo_phrase("undo the last commit") is False


def test_workspace_guard_blocks_traversal_outside_and_symlinks(tmp_path: Path) -> None:
    workspace = tmp_path / "repo"
    workspace.mkdir()
    inside = workspace / "notes.txt"
    inside.write_text("ok", encoding="utf-8")

    outside = tmp_path / "secret.txt"
    outside.write_text("nope", encoding="utf-8")
    escape_link = workspace / "escape.txt"
    escape_link.symlink_to(outside)

    guard = WorkspaceGuard(workspace)
    assert guard.resolve("notes.txt") == inside.resolve()
    assert guard.resolve(inside) == inside.resolve()

    with pytest.raises(WorkspaceViolationError):
        guard.resolve("../secret.txt")

    with pytest.raises(WorkspaceViolationError):
        guard.resolve(outside)

    with pytest.raises(WorkspaceViolationError):
        guard.resolve("escape.txt")


async def test_read_tool_runs_without_confirmation_and_is_audited(tmp_path: Path) -> None:
    log_dir = tmp_path / "logs"
    registry = ToolRegistry(
        workspace=WorkspaceGuard(tmp_path / "repo"),
        gate=ConfirmationGate(bus=None, timeout_s=0.1),
        undo=UndoManager(tmp_path / "undo"),
        audit=AuditLog(log_dir),
    )
    (tmp_path / "repo").mkdir()
    (tmp_path / "repo" / "a.txt").write_text("hello", encoding="utf-8")

    @tool(risk=RiskLevel.READ)
    def read_note(path: str) -> str:
        """Read a workspace note."""
        return registry.workspace.resolve(path).read_text(encoding="utf-8")

    registry.register(read_note)
    result = await registry.execute("read_note", {"path": "a.txt"})
    assert result == "hello"

    entries = _read_audit_entries(log_dir)
    assert len(entries) == 1
    assert entries[0]["status"] == "executed"
    assert entries[0]["risk"] == "read"


@pytest.mark.parametrize(
    ("reply", "expected_run", "expected_status"),
    [
        ("confirm", True, "confirmed:executed"),
        ("yes, do it", True, "confirmed:executed"),
        ("cancel", False, "denied"),
        ("no", False, "denied"),
        ("uh maybe", False, "denied"),  # fail closed on ambiguity
    ],
)
async def test_destructive_tool_confirm_flow(
    tmp_path: Path,
    reply: str,
    expected_run: bool,
    expected_status: str,
) -> None:
    bus = EventBus()
    spoken_prompts: list[str] = []
    confirm_events: list[Event] = []
    ran = False

    async def speak(text: str) -> None:
        spoken_prompts.append(text)
        # Simulate the user answering immediately after hearing the prompt.
        await bus.emit(EventType.TRANSCRIPT, source="test", text=reply)

    async def on_confirm(event: Event) -> None:
        confirm_events.append(event)

    bus.subscribe(EventType.CONFIRM_REQUEST, on_confirm)

    log_dir = tmp_path / "logs"
    registry = ToolRegistry(
        workspace=WorkspaceGuard(tmp_path / "repo"),
        gate=ConfirmationGate(bus=bus, speak=speak, timeout_s=1.0),
        undo=UndoManager(tmp_path / "undo"),
        audit=AuditLog(log_dir),
    )

    @tool(
        risk=RiskLevel.DESTRUCTIVE,
        summarize=lambda args: f"I'll delete {args['count']} files in src. Confirm?",
    )
    def delete_files(count: int) -> str:
        """Delete files."""
        nonlocal ran
        ran = True
        return f"deleted {count}"

    registry.register(delete_files)
    output = await registry.execute("delete_files", {"count": 3})

    assert spoken_prompts == ["I'll delete 3 files in src. Confirm?"]
    assert len(confirm_events) == 1
    assert ran is expected_run
    if expected_run:
        assert output == "deleted 3"
    else:
        assert output.startswith("Cancelled:")

    entries = _read_audit_entries(log_dir)
    assert entries[-1]["status"] == expected_status


async def test_confirm_timeout_cancels_action(tmp_path: Path) -> None:
    log_dir = tmp_path / "logs"
    registry = ToolRegistry(
        workspace=WorkspaceGuard(tmp_path / "repo"),
        gate=ConfirmationGate(bus=None, timeout_s=0.04),
        undo=UndoManager(tmp_path / "undo"),
        audit=AuditLog(log_dir),
    )
    ran = False

    @tool(risk=RiskLevel.DESTRUCTIVE)
    def wipe() -> str:
        """Wipe workspace."""
        nonlocal ran
        ran = True
        return "wiped"

    registry.register(wipe)
    output = await registry.execute("wipe", {})
    assert not ran
    assert "timed out" in output
    assert _read_audit_entries(log_dir)[-1]["status"] == "timeout"


async def test_write_tool_refuses_escape_and_supports_undo(tmp_path: Path) -> None:
    repo = tmp_path / "repo"
    repo.mkdir()
    target = repo / "note.txt"
    target.write_text("original", encoding="utf-8")

    bus = EventBus()
    log_dir = tmp_path / "logs"

    async def auto_confirm(_prompt: str) -> None:
        await asyncio.sleep(0)
        await bus.emit(EventType.TRANSCRIPT, source="test", text="confirm")

    registry = ToolRegistry(
        workspace=WorkspaceGuard(repo),
        gate=ConfirmationGate(bus=bus, speak=auto_confirm, timeout_s=1.0),
        undo=UndoManager(tmp_path / "undo"),
        audit=AuditLog(log_dir),
    )

    @tool(risk=RiskLevel.WRITE)
    def write_file(path: str, content: str) -> str:
        """Write content to a file inside the workspace."""
        resolved = registry.workspace.resolve(path)
        resolved.write_text(content, encoding="utf-8")
        return f"wrote {path}"

    registry.register(write_file)

    # Escape attempt refused before even prompting.
    refused = await registry.execute("write_file", {"path": "../evil.txt", "content": "x"})
    assert refused.startswith("Refused:")
    assert _read_audit_entries(log_dir)[-1]["status"] == "refused"

    # Modifying existing file is snapshotted and undo restores original content.
    assert await registry.execute("write_file", {"path": "note.txt", "content": "updated"}) == (
        "wrote note.txt"
    )
    assert target.read_text(encoding="utf-8") == "updated"
    assert registry.undo.undo_last() is not None
    assert target.read_text(encoding="utf-8") == "original"

    # Creating a new file is snapshotted and undo removes it.
    created = repo / "new.txt"
    await registry.execute("write_file", {"path": "new.txt", "content": "brand new"})
    assert created.is_file()
    registry.undo.undo_last()
    assert not created.exists()


async def test_registry_plugs_into_agent_loop(tmp_path: Path) -> None:
    repo = tmp_path / "repo"
    repo.mkdir()
    (repo / "README.md").write_text("loupe", encoding="utf-8")

    registry = ToolRegistry(
        workspace=WorkspaceGuard(repo),
        gate=ConfirmationGate(bus=None),
        undo=UndoManager(tmp_path / "undo"),
        audit=AuditLog(tmp_path / "logs"),
    )

    @tool(risk=RiskLevel.READ)
    def read_text(path: str) -> str:
        """Read a UTF-8 file."""
        return registry.workspace.resolve(path).read_text(encoding="utf-8")

    registry.register(read_text)
    agent = Agent(
        provider=_OneToolProvider(ToolCall(name="read_text", arguments={"path": "README.md"})),
        tools=registry.to_agent_tools(),
        bus=None,
    )
    reply = await agent.run("read README.md")
    assert reply.say == "loupe"
    assert reply.tool_calls == 1

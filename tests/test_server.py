"""Tests for loupe.server (FastAPI REST endpoints, WebSocket /ws event stream, 127.0.0.1 bind)."""

from __future__ import annotations

import asyncio
from pathlib import Path

from fastapi.testclient import TestClient

from loupe.events import EventBus, EventType
from loupe.memory import MemoryStore
from loupe.server import DEFAULT_SERVER_PORT, SERVER_HOST, create_app
from loupe.session import Session, SessionState
from loupe.tools import AuditLog, ConfirmationGate, ToolRegistry, UndoManager, WorkspaceGuard


def _build_test_stack(tmp_path: Path):
    ws = tmp_path / "repo"
    ws.mkdir()
    (ws / "README.md").write_text("# Loupe\n", encoding="utf-8")
    (ws / "src").mkdir()
    (ws / "src" / "app.py").write_text("print('hi')\n", encoding="utf-8")

    other = tmp_path / "other_project"
    other.mkdir()

    bus = EventBus()
    memory = MemoryStore(tmp_path / "loupe.db")
    sid = memory.start_session(ws)
    memory.add_message(sid, "user", "hello")
    memory.end_session(sid, summary="Greeted user.")

    session = Session(bus=bus, chime=lambda: None)
    gate = ConfirmationGate(bus=bus, timeout_s=2.0)
    registry = ToolRegistry(
        workspace=WorkspaceGuard(ws),
        gate=gate,
        undo=UndoManager(tmp_path / "undo"),
        audit=AuditLog(tmp_path / "logs"),
    )
    app = create_app(bus=bus, session=session, registry=registry, memory=memory)
    return app, bus, session, registry, memory, ws, other


def test_server_defaults_strictly_to_localhost_7420() -> None:
    assert SERVER_HOST == "127.0.0.1"
    assert DEFAULT_SERVER_PORT == 7420


def test_rest_endpoints_sessions_files_workspace_confirm_cancel(tmp_path: Path) -> None:
    app, _bus, session, registry, memory, ws, other = _build_test_stack(tmp_path)
    try:
        client = TestClient(app)

        # /sessions
        sessions_resp = client.get("/sessions")
        assert sessions_resp.status_code == 200
        sessions = sessions_resp.json()["sessions"]
        assert len(sessions) == 1
        assert sessions[0]["project"] == "repo"

        # /files (dir, file, traversal blocked, missing 404)
        dir_resp = client.get("/files", params={"path": "."})
        assert dir_resp.status_code == 200
        assert dir_resp.json()["kind"] == "dir"
        names = [e["name"] for e in dir_resp.json()["entries"]]
        assert "README.md" in names and "src" in names

        file_resp = client.get("/files", params={"path": "src/app.py"})
        assert file_resp.status_code == 200
        assert file_resp.json()["kind"] == "file"
        assert "print('hi')" in file_resp.json()["content"]

        assert client.get("/files", params={"path": "../other_project"}).status_code == 403
        assert client.get("/files", params={"path": "does_not_exist.py"}).status_code == 404

        # POST /workspace
        assert client.post("/workspace", json={"path": str(other)}).status_code == 200
        assert registry.workspace.root == other.resolve()
        assert (
            client.post("/workspace", json={"path": str(tmp_path / "missing")}).status_code == 404
        )
        assert client.post("/workspace", json={"path": str(ws)}).status_code == 200

        # POST /confirm (when nothing pending -> delivered=False)
        confirm_idle = client.post("/confirm", json={"approved": True})
        assert confirm_idle.status_code == 200
        assert confirm_idle.json()["delivered"] is False

        # POST /cancel
        asyncio.run(session.transition(SessionState.THINKING, reason="test"))
        cancel_resp = client.post("/cancel")
        assert cancel_resp.status_code == 200
        assert cancel_resp.json() == {"cancelled": True}
        assert session.state == SessionState.IDLE
    finally:
        memory.close()


def test_websocket_streams_every_event_bus_event(tmp_path: Path) -> None:
    app, bus, _session, _registry, memory, _ws, _other = _build_test_stack(tmp_path)
    try:
        client = TestClient(app)
        with client.websocket_connect("/ws") as ws:
            hello = ws.receive_json()
            assert hello["type"] == "hello"

            events_to_emit = [
                (EventType.STATE_CHANGE, {"from": "idle", "to": "listening"}),
                (EventType.PARTIAL_TRANSCRIPT, {"text": "open pro"}),
                (EventType.MIC_LEVEL, {"dbfs": -22.5}),
                (EventType.TOOL_CALL, {"tool": "apply_patch"}),
                (EventType.CONFIRM_REQUEST, {"tool": "apply_patch", "preview": "+new line"}),
                (EventType.SPEAK, {"text": "Confirm?"}),
                (EventType.FILE_CREATED, {"name": "q4_review.pptx"}),
            ]
            for ev_type, payload in events_to_emit:
                asyncio.run(bus.emit(ev_type, source="test", **payload))
                msg = ws.receive_json()
                assert msg["type"] == ev_type.value
                for key, value in payload.items():
                    assert msg["payload"][key] == value

            # Typed browser message sent over /ws echoes back as a transcript event.
            ws.send_json({"action": "message", "text": "hello from browser"})
            echoed = ws.receive_json()
            assert echoed["type"] == EventType.TRANSCRIPT.value
            assert echoed["source"] == "browser"
            assert echoed["payload"]["text"] == "hello from browser"

            # Mode toggle tells the server to switch between typing and voice.
            ws.send_json({"action": "set_mode", "mode": "voice"})
            mode_evt = ws.receive_json()
            assert mode_evt["type"] == EventType.MODE_CHANGE.value
            assert mode_evt["payload"]["mode"] == "voice"
    finally:
        memory.close()


def test_server_serves_built_static_ui(tmp_path: Path) -> None:
    app, _bus, _session, _registry, memory, _ws, _other = _build_test_stack(tmp_path)
    try:
        client = TestClient(app)
        resp = client.get("/")
        assert resp.status_code == 200
        assert "text/html" in resp.headers["content-type"]
        assert '<div id="root"></div>' in resp.text
    finally:
        memory.close()

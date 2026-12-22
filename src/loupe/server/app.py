"""FastAPI + WebSocket server bound strictly to 127.0.0.1:7420, serving the browser UI."""

from __future__ import annotations

import asyncio
from dataclasses import asdict
from pathlib import Path
from typing import TYPE_CHECKING, Any

from fastapi import FastAPI, HTTPException, Query, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from loupe import __version__
from loupe.events import Event, EventBus, EventType
from loupe.log import get_logger
from loupe.memory import MemoryStore
from loupe.session import Session
from loupe.tools import ToolRegistry, WorkspaceViolationError

if TYPE_CHECKING:
    from loupe.session_modes import AgentSession

logger = get_logger(__name__)

SERVER_HOST: str = "127.0.0.1"
DEFAULT_SERVER_PORT: int = 7420
STATIC_DIR: Path = Path(__file__).resolve().parent / "static"


class WorkspaceRequest(BaseModel):
    path: str


class ConfirmRequest(BaseModel):
    approved: bool = True
    text: str | None = None


class MessageRequest(BaseModel):
    text: str


class ModeRequest(BaseModel):
    mode: str


class WebSocketHub:
    """Broadcasts every EventBus event as JSON to all connected ``/ws`` clients."""

    def __init__(self, bus: EventBus) -> None:
        self.bus = bus
        self._clients: set[WebSocket] = set()
        self._attached = False

    def attach(self) -> None:
        if not self._attached:
            self.bus.subscribe_all(self._broadcast)
            self._attached = True

    def detach(self) -> None:
        if self._attached:
            self.bus.unsubscribe_all(self._broadcast)
            self._attached = False

    async def connect(self, ws: WebSocket, *, hello: dict[str, Any]) -> None:
        await ws.accept()
        self._clients.add(ws)
        await ws.send_json({"type": "hello", "payload": hello})

    def disconnect(self, ws: WebSocket) -> None:
        self._clients.discard(ws)

    async def _broadcast(self, event: Event) -> None:
        if not self._clients:
            return
        message = {
            "type": event.type.value,
            "source": event.source,
            "timestamp": event.timestamp,
            "payload": event.payload,
        }
        stale: list[WebSocket] = []
        for client in list(self._clients):
            try:
                await client.send_json(message)
            except Exception:
                stale.append(client)
        for client in stale:
            self._clients.discard(client)


def create_app(
    *,
    bus: EventBus,
    session: Session | None = None,
    agent_session: AgentSession | None = None,
    registry: ToolRegistry | None = None,
    memory: MemoryStore | None = None,
    static_dir: Path | None = None,
) -> FastAPI:
    """Create the local FastAPI app serving the browser UI, REST routes, and ``/ws``."""
    app = FastAPI(title="Loupe Server", version=__version__)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=[
            "http://localhost:5173",
            "http://127.0.0.1:5173",
            "http://localhost:7420",
            "http://127.0.0.1:7420",
        ],
        allow_methods=["*"],
        allow_headers=["*"],
    )

    hub = WebSocketHub(bus)
    hub.attach()
    app.state.hub = hub
    bg_tasks: set[asyncio.Task[Any]] = set()

    ui_dir = static_dir or STATIC_DIR
    assets_dir = ui_dir / "assets"
    if assets_dir.is_dir():
        app.mount("/assets", StaticFiles(directory=str(assets_dir)), name="assets")

    def _current_state() -> str:
        if agent_session is not None:
            return agent_session.voice_state
        if session is not None:
            return session.state.value
        return "idle"

    def _current_mode() -> str:
        if agent_session is not None:
            return agent_session.mode.value
        return "voice" if session is not None else "typing"

    def _mic_active() -> bool:
        return agent_session.mic_active if agent_session is not None else False

    async def _handle_message(text: str) -> dict[str, Any]:
        cleaned = text.strip()
        if not cleaned:
            return {"accepted": False}
        await bus.emit(
            EventType.TRANSCRIPT,
            source="browser",
            text=cleaned,
            language="en",
            duration=0.0,
        )
        if agent_session is not None:
            task = asyncio.create_task(agent_session.handle_input(cleaned, source="browser"))
            bg_tasks.add(task)
            task.add_done_callback(bg_tasks.discard)
        return {"accepted": True, "text": cleaned}

    async def _handle_set_mode(mode_name: str) -> dict[str, Any]:
        choice = mode_name.lower().strip()
        if choice not in ("typing", "voice"):
            raise HTTPException(status_code=400, detail="Mode must be 'typing' or 'voice'.")
        if agent_session is not None:
            agent_session.set_mode(choice)
            mic_on = agent_session.mic_active
        else:
            mic_on = choice == "voice"
        await bus.emit(
            EventType.MODE_CHANGE,
            source="server",
            mode=choice,
            mic_active=mic_on,
        )
        return {"mode": choice, "mic_active": mic_on}

    @app.get("/", response_model=None)
    async def serve_index() -> FileResponse | JSONResponse:
        index_file = ui_dir / "index.html"
        if index_file.is_file():
            return FileResponse(str(index_file), media_type="text/html")
        return JSONResponse(
            status_code=503,
            content={
                "error": "UI static files not built yet.",
                "hint": "Run `make ui` to build ui/ into src/loupe/server/static/.",
            },
        )

    @app.get("/health")
    async def health() -> dict[str, Any]:
        return {
            "ok": True,
            "version": __version__,
            "host": SERVER_HOST,
            "mode": _current_mode(),
            "mic_active": _mic_active(),
            "state": _current_state(),
            "workspace": str(registry.workspace.root) if registry is not None else None,
        }

    @app.get("/sessions")
    async def list_sessions(limit: int = Query(default=50, ge=1, le=200)) -> dict[str, Any]:
        if memory is None:
            return {"sessions": []}
        sessions = memory.list_sessions(limit=limit)
        return {"sessions": [asdict(s) for s in sessions]}

    @app.get("/files")
    async def get_files(path: str = Query(default=".")) -> dict[str, Any]:
        if registry is None:
            raise HTTPException(status_code=503, detail="Workspace registry is unavailable.")
        try:
            target = registry.workspace.resolve(path)
        except WorkspaceViolationError as exc:
            raise HTTPException(status_code=403, detail=str(exc)) from exc

        if not target.exists():
            raise HTTPException(status_code=404, detail=f"Path not found: {path}")

        root_prefix = str(registry.workspace.root)
        rel_path = (
            "."
            if target == registry.workspace.root
            else str(target).removeprefix(root_prefix + "/")
        )

        if target.is_dir():
            entries = sorted(target.iterdir(), key=lambda p: (not p.is_dir(), p.name.lower()))
            return {
                "kind": "dir",
                "path": rel_path,
                "workspace": root_prefix,
                "entries": [
                    {
                        "name": entry.name,
                        "path": str(entry).removeprefix(root_prefix + "/"),
                        "is_dir": entry.is_dir(),
                        "size": entry.stat().st_size if entry.is_file() else 0,
                    }
                    for entry in entries
                ],
            }

        text = target.read_text(encoding="utf-8", errors="replace")
        return {
            "kind": "file",
            "path": rel_path,
            "workspace": root_prefix,
            "content": text,
        }

    @app.get("/raw")
    async def get_raw_file(path: str = Query(...)) -> FileResponse:
        if registry is None:
            raise HTTPException(status_code=503, detail="Workspace registry is unavailable.")
        try:
            target = registry.workspace.resolve(path)
        except WorkspaceViolationError as exc:
            raise HTTPException(status_code=403, detail=str(exc)) from exc
        if not target.is_file():
            raise HTTPException(status_code=404, detail=f"File not found: {path}")
        return FileResponse(path=str(target))

    @app.post("/workspace")
    async def set_workspace(req: WorkspaceRequest) -> dict[str, Any]:
        if registry is None:
            raise HTTPException(status_code=503, detail="Workspace registry is unavailable.")
        try:
            resolved = registry.workspace.set_root(Path(req.path))
        except FileNotFoundError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        return {"workspace": str(resolved)}

    @app.post("/message")
    async def post_message(req: MessageRequest) -> dict[str, Any]:
        return await _handle_message(req.text)

    @app.post("/mode")
    async def post_mode(req: ModeRequest) -> dict[str, Any]:
        return await _handle_set_mode(req.mode)

    @app.post("/confirm")
    async def confirm(req: ConfirmRequest) -> dict[str, Any]:
        if registry is None:
            raise HTTPException(status_code=503, detail="Confirmation gate is unavailable.")
        reply_text = req.text or ("confirm" if req.approved else "cancel")
        delivered = registry.gate.submit_reply(reply_text)
        return {"delivered": delivered, "reply": reply_text}

    @app.post("/cancel")
    async def cancel() -> dict[str, Any]:
        if session is not None:
            await session.cancel(reason="api")
        if registry is not None:
            registry.gate.submit_reply("cancel")
        return {"cancelled": True}

    @app.websocket("/ws")
    async def websocket_endpoint(ws: WebSocket) -> None:
        hello = {
            "version": __version__,
            "mode": _current_mode(),
            "mic_active": _mic_active(),
            "state": _current_state(),
            "workspace": str(registry.workspace.root) if registry is not None else None,
        }
        await hub.connect(ws, hello=hello)
        try:
            while True:
                data = await ws.receive_json()
                action = str(data.get("action", "")).lower()
                if action == "message":
                    await _handle_message(str(data.get("text", "")))
                elif action == "set_mode":
                    await _handle_set_mode(str(data.get("mode", "typing")))
                elif action == "cancel" and session is not None:
                    await session.cancel(reason="ws")
                elif action == "confirm" and registry is not None:
                    approved = bool(data.get("approved", True))
                    registry.gate.submit_reply("confirm" if approved else "cancel")
        except WebSocketDisconnect:
            hub.disconnect(ws)
        except Exception:
            hub.disconnect(ws)

    return app


async def serve_app(
    app: FastAPI,
    *,
    port: int = DEFAULT_SERVER_PORT,
    stop_event: asyncio.Event | None = None,
) -> None:
    """Run Uvicorn on ``127.0.0.1:port`` inside the current asyncio event loop."""
    import uvicorn

    config = uvicorn.Config(
        app,
        host=SERVER_HOST,  # Strictly localhost only.
        port=port,
        log_level="warning",
        access_log=False,
    )
    server = uvicorn.Server(config)
    if stop_event is None:
        await server.serve()
        return

    serve_task = asyncio.create_task(server.serve())
    stop_task = asyncio.create_task(stop_event.wait())
    try:
        done, _ = await asyncio.wait(
            {serve_task, stop_task},
            return_when=asyncio.FIRST_COMPLETED,
        )
        if stop_task in done:
            server.should_exit = True
            await serve_task
    finally:
        stop_task.cancel()
        if not serve_task.done():
            server.should_exit = True
            await serve_task

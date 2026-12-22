"""FastAPI + WebSocket server bound strictly to 127.0.0.1, serving the browser UI."""

from __future__ import annotations

import asyncio
import socket
import threading
import time
import traceback
from dataclasses import asdict
from pathlib import Path
from typing import TYPE_CHECKING, Any

from fastapi import FastAPI, HTTPException, Query, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, HTMLResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from loupe import __version__
from loupe.events import Event, EventBus, EventType
from loupe.events import bus as default_bus
from loupe.log import get_logger
from loupe.memory import MemoryStore
from loupe.session import Session
from loupe.tools import ToolRegistry, WorkspaceViolationError

if TYPE_CHECKING:
    from loupe.session_modes import AgentSession

logger = get_logger(__name__)

SERVER_HOST: str = "127.0.0.1"
DEFAULT_SERVER_PORT: int = 7420
FALLBACK_PORTS: tuple[int, ...] = tuple(range(7420, 7430))
STATIC_DIR: Path = Path(__file__).resolve().parent / "static"
UI_MISSING_MESSAGE: str = "UI not built — run: make ui"

_FALLBACK_HTML: str = (
    "<!doctype html>"
    "<html lang='en'>"
    "<head><meta charset='utf-8'/><title>Loupe</title>"
    "<style>"
    "body{margin:0;height:100vh;display:flex;align-items:center;justify-content:center;"
    "background:#09090b;color:#f4f4f5;font-family:-apple-system,BlinkMacSystemFont,sans-serif;}"
    ".card{border:1px solid rgba(255,255,255,.12);border-radius:16px;padding:32px 40px;"
    "background:#111117;text-align:center;max-width:460px;}"
    "code{background:rgba(167,139,250,.18);color:#ddd6fe;padding:2px 8px;border-radius:6px;}"
    "</style></head>"
    "<body><div class='card'>"
    "<h1>Loupe</h1>"
    "<p>UI not built &mdash; run: <code>make ui</code></p>"
    "</div></body></html>"
)


def has_built_ui(static_dir: Path | None = None) -> bool:
    """Return True when the built React UI ``index.html`` exists in ``static_dir``."""
    target = static_dir or STATIC_DIR
    return (target / "index.html").is_file()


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
    fastapi_app = FastAPI(title="Loupe Server", version=__version__)
    fastapi_app.add_middleware(
        CORSMiddleware,
        allow_origins=[
            "http://localhost:5173",
            "http://127.0.0.1:5173",
            *[f"http://localhost:{p}" for p in FALLBACK_PORTS],
            *[f"http://127.0.0.1:{p}" for p in FALLBACK_PORTS],
        ],
        allow_methods=["*"],
        allow_headers=["*"],
    )

    hub = WebSocketHub(bus)
    hub.attach()
    fastapi_app.state.hub = hub
    bg_tasks: set[asyncio.Task[Any]] = set()

    ui_dir = static_dir or STATIC_DIR
    assets_dir = ui_dir / "assets"
    if assets_dir.is_dir():
        fastapi_app.mount("/assets", StaticFiles(directory=str(assets_dir)), name="assets")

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
            main_loop = agent_session._main_loop
            if main_loop is not None and main_loop.is_running():
                asyncio.run_coroutine_threadsafe(
                    agent_session.handle_input(cleaned, source="browser"),
                    main_loop,
                )
            else:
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

    @fastapi_app.get("/", response_model=None)
    async def serve_index() -> FileResponse | HTMLResponse:
        index_file = ui_dir / "index.html"
        if index_file.is_file():
            return FileResponse(str(index_file), media_type="text/html")
        return HTMLResponse(content=_FALLBACK_HTML, status_code=200)

    @fastapi_app.get("/health")
    async def health() -> dict[str, Any]:
        return {
            "ok": True,
            "version": __version__,
            "host": SERVER_HOST,
            "ui_built": has_built_ui(ui_dir),
            "mode": _current_mode(),
            "mic_active": _mic_active(),
            "state": _current_state(),
            "workspace": str(registry.workspace.root) if registry is not None else None,
        }

    @fastapi_app.get("/sessions")
    async def list_sessions(limit: int = Query(default=50, ge=1, le=200)) -> dict[str, Any]:
        if memory is None:
            return {"sessions": []}
        sessions = memory.list_sessions(limit=limit)
        return {"sessions": [asdict(s) for s in sessions]}

    @fastapi_app.get("/files")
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

    @fastapi_app.get("/raw")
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

    @fastapi_app.post("/workspace")
    async def set_workspace(req: WorkspaceRequest) -> dict[str, Any]:
        if registry is None:
            raise HTTPException(status_code=503, detail="Workspace registry is unavailable.")
        try:
            resolved = registry.workspace.set_root(Path(req.path))
        except FileNotFoundError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        return {"workspace": str(resolved)}

    @fastapi_app.post("/message")
    async def post_message(req: MessageRequest) -> dict[str, Any]:
        return await _handle_message(req.text)

    @fastapi_app.post("/mode")
    async def post_mode(req: ModeRequest) -> dict[str, Any]:
        return await _handle_set_mode(req.mode)

    @fastapi_app.post("/confirm")
    async def confirm(req: ConfirmRequest) -> dict[str, Any]:
        if registry is None:
            raise HTTPException(status_code=503, detail="Confirmation gate is unavailable.")
        reply_text = req.text or ("confirm" if req.approved else "cancel")
        delivered = registry.gate.submit_reply(reply_text)
        return {"delivered": delivered, "reply": reply_text}

    @fastapi_app.post("/cancel")
    async def cancel() -> dict[str, Any]:
        if session is not None:
            await session.cancel(reason="api")
        if registry is not None:
            registry.gate.submit_reply("cancel")
        return {"cancelled": True}

    @fastapi_app.websocket("/ws")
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

    return fastapi_app


def _is_port_free(host: str, port: int) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            sock.bind((host, port))
            return True
        except OSError:
            return False


def pick_available_port(
    preferred_port: int = DEFAULT_SERVER_PORT,
    *,
    host: str = SERVER_HOST,
    fallback_ports: tuple[int, ...] = FALLBACK_PORTS,
) -> int:
    """Return ``preferred_port`` if free, else the first free port in ``7421..7429``."""
    candidates = [preferred_port, *(p for p in fallback_ports if p != preferred_port)]
    for port in candidates:
        if _is_port_free(host, port):
            return port
    raise RuntimeError(f"No free port available on {host} in {candidates}.")


def wait_for_port(host: str, port: int, *, timeout_s: float = 10.0) -> bool:
    """Poll until ``host:port`` accepts TCP connections or ``timeout_s`` elapses."""
    deadline = time.monotonic() + timeout_s
    while time.monotonic() < deadline:
        try:
            with socket.create_connection((host, port), timeout=0.25):
                return True
        except OSError:
            time.sleep(0.05)
    return False


class BackgroundServer:
    """Runs FastAPI/Uvicorn on ``127.0.0.1`` inside a non-daemon background thread."""

    def __init__(
        self,
        fastapi_app: FastAPI,
        *,
        host: str = SERVER_HOST,
        preferred_port: int = DEFAULT_SERVER_PORT,
        fallback_ports: tuple[int, ...] = FALLBACK_PORTS,
    ) -> None:
        self.app = fastapi_app
        self.host = host
        self.preferred_port = preferred_port
        self.fallback_ports = fallback_ports
        self.port: int | None = None
        self._server: Any | None = None
        self._thread: threading.Thread | None = None
        self._error: str | None = None

    @property
    def is_running(self) -> bool:
        return self._thread is not None and self._thread.is_alive()

    @property
    def url(self) -> str:
        if self.port is None:
            raise RuntimeError("BackgroundServer has not started yet.")
        return f"http://{self.host}:{self.port}"

    def start(self, *, ready_timeout_s: float = 10.0) -> str:
        """Bind a free port (7420-7429), start Uvicorn, and wait until it accepts connections."""
        if self.is_running and self.port is not None:
            return self.url

        import uvicorn

        port = pick_available_port(
            self.preferred_port,
            host=self.host,
            fallback_ports=self.fallback_ports,
        )
        self.port = port
        self._error = None

        config = uvicorn.Config(
            self.app,
            host=self.host,
            port=port,
            log_level="warning",
            access_log=False,
        )
        server = uvicorn.Server(config)
        self._server = server

        def _serve() -> None:
            try:
                server.run()
            except BaseException:
                self._error = traceback.format_exc()

        thread = threading.Thread(
            target=_serve,
            name=f"loupe-web-{port}",
            daemon=False,
        )
        self._thread = thread
        thread.start()

        deadline = time.monotonic() + ready_timeout_s
        while time.monotonic() < deadline:
            if self._error is not None:
                raise RuntimeError(f"Loupe web server failed to start:\n{self._error}")
            if not thread.is_alive():
                raise RuntimeError(
                    f"Loupe web server exited unexpectedly before binding {self.host}:{port}."
                )
            try:
                with socket.create_connection((self.host, port), timeout=0.2):
                    return self.url
            except OSError:
                time.sleep(0.05)

        self.stop()
        raise RuntimeError(
            f"Loupe web server did not accept connections on {self.host}:{port} "
            f"within {ready_timeout_s:.0f}s."
        )

    def stop(self, *, timeout_s: float = 5.0) -> None:
        """Gracefully stop Uvicorn and join the background thread."""
        if self._server is not None:
            self._server.should_exit = True
        if self._thread is not None and self._thread.is_alive():
            self._thread.join(timeout=timeout_s)
        self._thread = None
        self._server = None


async def serve_app(
    fastapi_app: FastAPI,
    *,
    port: int = DEFAULT_SERVER_PORT,
    stop_event: asyncio.Event | None = None,
) -> None:
    """Run Uvicorn on ``127.0.0.1:port`` inside the current asyncio event loop."""
    import uvicorn

    config = uvicorn.Config(
        fastapi_app,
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


# Module-level ASGI app so `uvicorn loupe.server.app:app` works out of the box.
app: FastAPI = create_app(bus=default_bus)

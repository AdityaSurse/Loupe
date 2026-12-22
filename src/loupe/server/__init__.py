"""FastAPI + WebSocket backend server driving Loupe's local browser UI."""

from loupe.server.app import (
    DEFAULT_SERVER_PORT,
    FALLBACK_PORTS,
    SERVER_HOST,
    STATIC_DIR,
    UI_MISSING_MESSAGE,
    BackgroundServer,
    ConfirmRequest,
    MessageRequest,
    ModeRequest,
    WebSocketHub,
    WorkspaceRequest,
    create_app,
    has_built_ui,
    pick_available_port,
    serve_app,
    wait_for_port,
)

# NOTE: Do NOT re-export `app` here, or it shadows the `loupe.server.app`
# submodule and breaks `uvicorn loupe.server.app:app` and `import loupe.server.app`.

__all__ = [
    "DEFAULT_SERVER_PORT",
    "FALLBACK_PORTS",
    "SERVER_HOST",
    "STATIC_DIR",
    "UI_MISSING_MESSAGE",
    "BackgroundServer",
    "ConfirmRequest",
    "MessageRequest",
    "ModeRequest",
    "WebSocketHub",
    "WorkspaceRequest",
    "create_app",
    "has_built_ui",
    "pick_available_port",
    "serve_app",
    "wait_for_port",
]

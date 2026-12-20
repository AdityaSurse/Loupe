"""FastAPI + WebSocket backend server driving Loupe's desktop UI."""

from loupe.server.app import (
    DEFAULT_SERVER_PORT,
    SERVER_HOST,
    ConfirmRequest,
    WebSocketHub,
    WorkspaceRequest,
    create_app,
    serve_app,
)

__all__ = [
    "DEFAULT_SERVER_PORT",
    "SERVER_HOST",
    "ConfirmRequest",
    "WebSocketHub",
    "WorkspaceRequest",
    "create_app",
    "serve_app",
]

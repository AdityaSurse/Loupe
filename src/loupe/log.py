"""Rich-based logging helpers for Loupe."""

from __future__ import annotations

import logging

from rich.console import Console
from rich.logging import RichHandler

_ROOT_LOGGER_NAME = "loupe"
console = Console()


def configure_logging(level: str = "INFO") -> logging.Logger:
    """Configure the root Loupe logger with a Rich handler (idempotent)."""
    logger = logging.getLogger(_ROOT_LOGGER_NAME)
    numeric_level = getattr(logging, level.upper(), logging.INFO)
    logger.setLevel(numeric_level)

    if not any(isinstance(handler, RichHandler) for handler in logger.handlers):
        handler = RichHandler(
            console=console,
            rich_tracebacks=True,
            show_path=False,
            markup=False,
        )
        handler.setFormatter(logging.Formatter("%(message)s", datefmt="[%X]"))
        logger.addHandler(handler)

    logger.propagate = False
    return logger


def get_logger(name: str) -> logging.Logger:
    """Return a child logger scoped under the ``loupe`` namespace."""
    full_name = name if name.startswith(f"{_ROOT_LOGGER_NAME}.") else f"{_ROOT_LOGGER_NAME}.{name}"
    return logging.getLogger(full_name)

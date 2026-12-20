"""One-sentence spoken error messages for common runtime failures."""

from __future__ import annotations

import urllib.error

import httpx


def _is_portaudio_error(exc: BaseException) -> bool:
    name = type(exc).__name__.lower()
    msg = str(exc).lower()
    return (
        "portaudio" in name
        or "portaudio" in msg
        or "no input device" in msg
        or "invalid input device" in msg
        or "microphone" in msg
    )


def friendly_error_message(exc: BaseException) -> str:
    """Translate runtime exceptions into a single calm, speakable sentence."""
    if _is_portaudio_error(exc):
        return "I lost access to your microphone, so please check that it's plugged in."

    if isinstance(exc, httpx.HTTPStatusError):
        status = exc.response.status_code
        if status == 429:
            return "Hugging Face rate-limited that request, so please try again in a moment."
        if status in (401, 403):
            return "Authentication failed for the model provider, so please check your API token."
        if status >= 500:
            return "The model server returned an internal error, so please try again shortly."
        return f"The model request failed with status {status}."

    if isinstance(exc, (httpx.TimeoutException, TimeoutError)):
        return "The model took too long to respond, so I stopped waiting."

    if isinstance(exc, (httpx.ConnectError, ConnectionRefusedError, urllib.error.URLError)):
        return "I can't reach Ollama right now, so please make sure it's running."

    detail = " ".join(str(exc).split())
    if not detail:
        return "Something went wrong while handling that request."
    return f"Something went wrong: {detail}."

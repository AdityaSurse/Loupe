"""LLM provider interface with streaming and JSON-schema tool calling."""

from __future__ import annotations

import json
import uuid
from collections.abc import AsyncIterator
from dataclasses import dataclass, field
from typing import Any, Protocol

import httpx

ChatMessage = dict[str, Any]

DEFAULT_OLLAMA_HOST: str = "http://127.0.0.1:11434"
DEFAULT_OLLAMA_MODEL: str = "qwen2.5-coder:7b"
DEFAULT_HF_BASE_URL: str = "https://router.huggingface.co/v1"
DEFAULT_HF_MODEL: str = "Qwen/Qwen2.5-Coder-32B-Instruct"


@dataclass(frozen=True, slots=True)
class ToolSchema:
    """JSON-schema description of a tool exposed to an LLM provider."""

    name: str
    description: str
    parameters: dict[str, Any]

    def to_openai_dict(self) -> dict[str, Any]:
        """Serialize into the standard OpenAI/Ollama function-tool schema."""
        return {
            "type": "function",
            "function": {
                "name": self.name,
                "description": self.description,
                "parameters": self.parameters,
            },
        }


@dataclass(frozen=True, slots=True)
class ToolCall:
    """A single tool invocation requested by the model."""

    name: str
    arguments: dict[str, Any] = field(default_factory=dict)
    id: str = field(default_factory=lambda: f"call_{uuid.uuid4().hex[:8]}")


@dataclass(frozen=True, slots=True)
class StreamChunk:
    """One incremental chunk emitted by ``LLMProvider.stream``."""

    text: str = ""
    tool_calls: tuple[ToolCall, ...] = ()
    done: bool = False


class LLMProvider(Protocol):
    """Common async streaming interface for local and hosted LLM backends."""

    name: str
    model: str

    def stream(
        self,
        messages: list[ChatMessage],
        *,
        tools: list[ToolSchema] | None = None,
    ) -> AsyncIterator[StreamChunk]: ...


def _parse_arguments(raw: Any) -> dict[str, Any]:
    if isinstance(raw, dict):
        return raw
    if isinstance(raw, str) and raw.strip():
        try:
            parsed = json.loads(raw)
            if isinstance(parsed, dict):
                return parsed
        except json.JSONDecodeError:
            pass
    return {}


class OllamaProvider:
    """Local planner provider talking to Ollama's ``/api/chat`` streaming endpoint."""

    name: str = "ollama"

    def __init__(
        self,
        model: str = DEFAULT_OLLAMA_MODEL,
        *,
        host: str = DEFAULT_OLLAMA_HOST,
        timeout: float = 120.0,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self.model = model
        self.host = host.rstrip("/")
        self.timeout = timeout
        self._transport = transport

    async def stream(
        self,
        messages: list[ChatMessage],
        *,
        tools: list[ToolSchema] | None = None,
    ) -> AsyncIterator[StreamChunk]:
        payload: dict[str, Any] = {
            "model": self.model,
            "messages": messages,
            "stream": True,
        }
        if tools:
            payload["tools"] = [tool.to_openai_dict() for tool in tools]

        url = f"{self.host}/api/chat"
        async with (
            httpx.AsyncClient(timeout=self.timeout, transport=self._transport) as client,
            client.stream("POST", url, json=payload) as response,
        ):
            response.raise_for_status()
            async for line in response.aiter_lines():
                if not line.strip():
                    continue
                data = json.loads(line)
                message = data.get("message") or {}
                text = str(message.get("content") or "")
                raw_calls = message.get("tool_calls") or []
                parsed_calls = tuple(
                    ToolCall(
                        id=str(call.get("id") or f"call_{uuid.uuid4().hex[:8]}"),
                        name=str((call.get("function") or {}).get("name", "")),
                        arguments=_parse_arguments((call.get("function") or {}).get("arguments")),
                    )
                    for call in raw_calls
                    if (call.get("function") or {}).get("name")
                )
                done = bool(data.get("done", False))
                if text or parsed_calls or done:
                    yield StreamChunk(text=text, tool_calls=parsed_calls, done=done)


class HFProvider:
    """Stronger model provider backed by Hugging Face's OpenAI-compatible Inference API."""

    name: str = "huggingface"

    def __init__(
        self,
        model: str = DEFAULT_HF_MODEL,
        *,
        token: str | None = None,
        base_url: str = DEFAULT_HF_BASE_URL,
        timeout: float = 120.0,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self.model = model
        self.token = token
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout
        self._transport = transport

    async def stream(
        self,
        messages: list[ChatMessage],
        *,
        tools: list[ToolSchema] | None = None,
    ) -> AsyncIterator[StreamChunk]:
        if not self.token:
            raise ValueError("HFProvider requires HF_TOKEN to be configured.")

        payload: dict[str, Any] = {
            "model": self.model,
            "messages": messages,
            "stream": True,
        }
        if tools:
            payload["tools"] = [tool.to_openai_dict() for tool in tools]

        headers = {
            "Authorization": f"Bearer {self.token}",
            "Content-Type": "application/json",
        }
        url = f"{self.base_url}/chat/completions"

        # Accumulate fragmented streaming tool_call deltas keyed by index.
        pending_calls: dict[int, dict[str, str]] = {}

        async with (
            httpx.AsyncClient(timeout=self.timeout, transport=self._transport) as client,
            client.stream("POST", url, headers=headers, json=payload) as response,
        ):
            response.raise_for_status()
            async for line in response.aiter_lines():
                if not line or not line.startswith("data:"):
                    continue
                body = line[5:].strip()
                if body == "[DONE]":
                    break
                data = json.loads(body)
                choices = data.get("choices") or []
                if not choices:
                    continue
                delta = choices[0].get("delta") or {}
                text = str(delta.get("content") or "")
                for call_delta in delta.get("tool_calls") or []:
                    idx = int(call_delta.get("index", 0))
                    entry = pending_calls.setdefault(
                        idx,
                        {"id": "", "name": "", "arguments": ""},
                    )
                    if call_delta.get("id"):
                        entry["id"] = str(call_delta["id"])
                    fn = call_delta.get("function") or {}
                    if fn.get("name"):
                        entry["name"] += str(fn["name"])
                    if fn.get("arguments"):
                        entry["arguments"] += str(fn["arguments"])
                if text:
                    yield StreamChunk(text=text)

        final_calls = tuple(
            ToolCall(
                id=entry["id"] or f"call_{uuid.uuid4().hex[:8]}",
                name=entry["name"],
                arguments=_parse_arguments(entry["arguments"]),
            )
            for _, entry in sorted(pending_calls.items())
            if entry["name"]
        )
        yield StreamChunk(tool_calls=final_calls, done=True)


def create_provider(
    provider: str = "ollama",
    *,
    model: str | None = None,
    ollama_host: str = DEFAULT_OLLAMA_HOST,
    hf_token: str | None = None,
) -> LLMProvider:
    """Instantiate either ``OllamaProvider`` (local) or ``HFProvider`` (Inference API)."""
    choice = provider.lower().strip()
    if choice in ("ollama", "local", "auto"):
        return OllamaProvider(model=model or DEFAULT_OLLAMA_MODEL, host=ollama_host)
    if choice in ("hf", "huggingface"):
        return HFProvider(model=model or DEFAULT_HF_MODEL, token=hf_token)
    raise ValueError(f"Unknown LLM provider: {provider!r} (expected 'ollama' or 'hf')")

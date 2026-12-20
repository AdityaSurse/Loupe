"""Lathe-inspired agent loop with two output channels (say & show) and tool calling."""

from __future__ import annotations

import json
import re
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Any

from loupe.brain.providers import ChatMessage, LLMProvider, ToolCall, ToolSchema
from loupe.events import EventBus, EventType
from loupe.events import bus as default_bus
from loupe.log import get_logger
from loupe.memory.store import DEFAULT_KEEP_LAST, compact_history
from loupe.mouth.tts import sanitize_for_speech

logger = get_logger(__name__)

MAX_STEPS: int = 15

SYSTEM_PROMPT: str = """\
You are Loupe, a concise, helpful voice-first AI agent running on macOS.

Voice context:
- The user is speaking to you out loud through speech-to-text, so transcripts may contain
  mishearings, homophones, or missing punctuation.
- When a request is unclear, ambiguous, or looks misheard, ask a short clarifying question
  instead of guessing.

Output format:
- Respond with a single JSON object containing exactly two string keys:
  {"say": "...", "show": "..."}
- "say": short, natural spoken reply (1-2 sentences max). Never include code blocks,
  markdown formatting, or long file paths in "say".
- "show": full visual detail for the desktop screen (explanations, code, diffs, tables).
"""

_JSON_FENCE_RE = re.compile(r"```(?:json)?\s*(\{[\s\S]*?\})\s*```", re.IGNORECASE)
_FIRST_SENTENCES_RE = re.compile(r"(?<=[.!?])\s+")


@dataclass(frozen=True, slots=True)
class AgentReply:
    """Two-channel answer produced by ``Agent.run``."""

    say: str
    show: str
    steps: int = 1
    tool_calls: int = 0


ToolHandler = Callable[[dict[str, Any]], Awaitable[str]]


@dataclass(frozen=True, slots=True)
class ToolSpec:
    """Registered tool combining its JSON schema and async execution handler."""

    schema: ToolSchema
    handler: ToolHandler


def _short_spoken_summary(text: str, max_sentences: int = 2) -> str:
    cleaned = sanitize_for_speech(text)
    if not cleaned:
        return "Done."
    parts = _FIRST_SENTENCES_RE.split(cleaned)
    return " ".join(parts[:max_sentences]).strip()


def _extract_json_object(raw: str) -> dict[str, Any] | None:
    stripped = raw.strip()
    candidates: list[str] = [stripped]
    fenced = _JSON_FENCE_RE.search(stripped)
    if fenced:
        candidates.insert(0, fenced.group(1))
    start = stripped.find("{")
    end = stripped.rfind("}")
    if start != -1 and end > start:
        candidates.append(stripped[start : end + 1])

    for candidate in candidates:
        try:
            data = json.loads(candidate)
            if isinstance(data, dict) and ("say" in data or "show" in data):
                return data
        except json.JSONDecodeError:
            continue
    return None


def parse_agent_reply(raw: str) -> AgentReply:
    """Parse a model response into ``say`` (spoken) and ``show`` (screen) channels."""
    parsed = _extract_json_object(raw)
    if parsed is not None:
        show = str(parsed.get("show") or parsed.get("say") or "").strip()
        say_raw = str(parsed.get("say") or show).strip()
        say = _short_spoken_summary(say_raw, max_sentences=2)
        return AgentReply(say=say, show=show or say)

    show = raw.strip()
    say = _short_spoken_summary(show, max_sentences=2)
    return AgentReply(say=say, show=show)


class Agent:
    """Executes the plan -> tool call -> observe -> answer loop up to ``max_steps``."""

    def __init__(
        self,
        provider: LLMProvider,
        *,
        tools: dict[str, ToolSpec] | None = None,
        system_prompt: str = SYSTEM_PROMPT,
        max_steps: int = MAX_STEPS,
        keep_last_messages: int = DEFAULT_KEEP_LAST,
        project_notes: str = "",
        bus: EventBus | None = default_bus,
    ) -> None:
        self.provider = provider
        self.tools: dict[str, ToolSpec] = dict(tools) if tools else {}
        self.system_prompt = system_prompt
        self.max_steps = max_steps
        self.keep_last_messages = keep_last_messages
        self.project_notes = project_notes
        self.bus = bus
        self.history: list[ChatMessage] = []

    def reset(self) -> None:
        """Clear accumulated conversation history."""
        self.history.clear()

    def load_history(self, messages: list[ChatMessage]) -> None:
        """Replace current history with restored messages (e.g. from last session)."""
        self.history = list(messages)

    def _build_messages(self) -> list[ChatMessage]:
        prompt = self.system_prompt
        if self.project_notes.strip():
            prompt = f"{prompt}\n\nProject notes (LOUPE.md):\n{self.project_notes.strip()}"
        compacted = compact_history(self.history, keep_last=self.keep_last_messages)
        return [{"role": "system", "content": prompt}, *compacted]

    def _tool_schemas(self) -> list[ToolSchema] | None:
        if not self.tools:
            return None
        return [spec.schema for spec in self.tools.values()]

    async def _run_tool(self, call: ToolCall) -> str:
        spec = self.tools.get(call.name)
        if spec is None:
            return f"Error: unknown tool '{call.name}'."
        try:
            return await spec.handler(call.arguments)
        except Exception as exc:
            logger.error("Tool %s failed: %s", call.name, exc, exc_info=exc)
            return f"Error executing {call.name}: {exc}"

    async def run(
        self,
        transcript: str,
        *,
        on_text_chunk: Callable[[str], Awaitable[None]] | None = None,
    ) -> AgentReply:
        """Process one spoken user turn and return a two-channel ``AgentReply``."""
        self.history.append({"role": "user", "content": transcript})
        if self.bus is not None:
            await self.bus.emit(
                EventType.THINKING,
                source="brain.agent",
                transcript=transcript,
                provider=self.provider.name,
                model=self.provider.model,
            )

        schemas = self._tool_schemas()
        total_tool_calls = 0

        for step in range(1, self.max_steps + 1):
            text_parts: list[str] = []
            requested_calls: list[ToolCall] = []

            async for chunk in self.provider.stream(self._build_messages(), tools=schemas):
                if chunk.text:
                    text_parts.append(chunk.text)
                    if on_text_chunk is not None:
                        await on_text_chunk(chunk.text)
                if chunk.tool_calls:
                    requested_calls.extend(chunk.tool_calls)

            content = "".join(text_parts)

            if requested_calls:
                self.history.append(
                    {
                        "role": "assistant",
                        "content": content,
                        "tool_calls": [
                            {
                                "id": call.id,
                                "type": "function",
                                "function": {
                                    "name": call.name,
                                    "arguments": call.arguments,
                                },
                            }
                            for call in requested_calls
                        ],
                    }
                )
                for call in requested_calls:
                    total_tool_calls += 1
                    if self.bus is not None:
                        await self.bus.emit(
                            EventType.TOOL_CALL,
                            source="brain.agent",
                            step=step,
                            tool=call.name,
                            arguments=call.arguments,
                        )
                    observation = await self._run_tool(call)
                    if self.bus is not None:
                        await self.bus.emit(
                            EventType.TOOL_RESULT,
                            source="brain.agent",
                            step=step,
                            tool=call.name,
                            result=observation,
                        )
                    self.history.append(
                        {
                            "role": "tool",
                            "tool_call_id": call.id,
                            "name": call.name,
                            "content": observation,
                        }
                    )
                continue

            parsed = parse_agent_reply(content)
            reply = AgentReply(
                say=parsed.say,
                show=parsed.show,
                steps=step,
                tool_calls=total_tool_calls,
            )
            self.history.append({"role": "assistant", "content": content})
            if self.bus is not None:
                await self.bus.emit(
                    EventType.REPLY,
                    source="brain.agent",
                    say=reply.say,
                    show=reply.show,
                    steps=reply.steps,
                    tool_calls=reply.tool_calls,
                )
            return reply

        fallback = AgentReply(
            say=(
                f"I hit my limit of {self.max_steps} steps before finishing. "
                "Would you like me to try again with a narrower request?"
            ),
            show=(
                f"Stopped after reaching max_steps={self.max_steps} "
                f"({total_tool_calls} tool call(s) executed)."
            ),
            steps=self.max_steps,
            tool_calls=total_tool_calls,
        )
        if self.bus is not None:
            await self.bus.emit(
                EventType.REPLY,
                source="brain.agent",
                say=fallback.say,
                show=fallback.show,
                steps=fallback.steps,
                tool_calls=fallback.tool_calls,
            )
        return fallback

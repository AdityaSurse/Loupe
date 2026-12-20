"""Tests for loupe.brain (providers, streaming, tool calling, two-channel agent loop)."""

from __future__ import annotations

import asyncio
import json
from collections.abc import AsyncIterator
from typing import Any

import httpx
import pytest

from loupe.brain import (
    MAX_STEPS,
    SYSTEM_PROMPT,
    Agent,
    ChatMessage,
    HFProvider,
    OllamaProvider,
    StreamChunk,
    ToolCall,
    ToolSchema,
    ToolSpec,
    create_provider,
    parse_agent_reply,
)
from loupe.events import Event, EventBus, EventType
from loupe.session import Session, SessionState


class _FakeProvider:
    name = "fake"
    model = "fake-coder"

    def __init__(self, turns: list[list[StreamChunk]]) -> None:
        self._turns = list(turns)
        self.calls: list[tuple[list[ChatMessage], list[ToolSchema] | None]] = []

    async def stream(
        self,
        messages: list[ChatMessage],
        *,
        tools: list[ToolSchema] | None = None,
    ) -> AsyncIterator[StreamChunk]:
        self.calls.append((list(messages), tools))
        chunks = self._turns.pop(0) if self._turns else [StreamChunk(text="", done=True)]
        for chunk in chunks:
            yield chunk


def test_system_prompt_handles_spoken_mishearings_and_two_channels() -> None:
    lower = SYSTEM_PROMPT.lower()
    assert "mishearing" in lower
    assert "clarifying question" in lower
    assert '"say"' in lower
    assert '"show"' in lower
    assert MAX_STEPS == 15


def test_parse_agent_reply_json_and_plain_text_fallback() -> None:
    json_raw = '```json\n{"say": "I checked the file.", "show": "Full diff:\\n+ print(1)"}\n```'
    reply = parse_agent_reply(json_raw)
    assert reply.say == "I checked the file."
    assert "Full diff:" in reply.show

    plain = (
        "Here is the snippet. First detail. Third sentence omitted from speech.\n"
        "```python\nx = 1\n```"
    )
    fallback = parse_agent_reply(plain)
    assert "x = 1" not in fallback.say
    assert "x = 1" in fallback.show
    assert fallback.say == "Here is the snippet. First detail."


async def test_agent_conversation_emits_two_channels_without_tools() -> None:
    bus = EventBus()
    events: list[Event] = []

    async def capture(event: Event) -> None:
        events.append(event)

    bus.subscribe(EventType.THINKING, capture)
    bus.subscribe(EventType.REPLY, capture)

    provider = _FakeProvider(
        [
            [
                StreamChunk(text='{"say": "Do you mean pytest '),
                StreamChunk(
                    text='or unittest?", "show": "Clarification: pytest vs unittest?"}',
                    done=True,
                ),
            ]
        ]
    )
    agent = Agent(provider=provider, bus=bus)
    reply = await agent.run("run pie test")

    assert reply.say == "Do you mean pytest or unittest?"
    assert reply.show == "Clarification: pytest vs unittest?"
    assert reply.steps == 1
    assert reply.tool_calls == 0
    assert provider.calls[0][1] is None
    assert [e.type for e in events] == [EventType.THINKING, EventType.REPLY]


async def test_agent_tool_calling_loop_executes_and_observes() -> None:
    bus = EventBus()
    seen: list[EventType] = []

    async def capture(event: Event) -> None:
        seen.append(event.type)

    for et in (EventType.TOOL_CALL, EventType.TOOL_RESULT, EventType.REPLY):
        bus.subscribe(et, capture)

    async def fake_read(args: dict[str, Any]) -> str:
        return f"contents of {args['path']}: version=0.1.0"

    tool = ToolSpec(
        schema=ToolSchema(
            name="read_file",
            description="Read a text file.",
            parameters={
                "type": "object",
                "properties": {"path": {"type": "string"}},
                "required": ["path"],
            },
        ),
        handler=fake_read,
    )

    provider = _FakeProvider(
        [
            [
                StreamChunk(
                    tool_calls=(ToolCall(id="c1", name="read_file", arguments={"path": "README"}),),
                    done=True,
                )
            ],
            [
                StreamChunk(
                    text='{"say": "Version is 0.1.0.", "show": "README reports version=0.1.0."}',
                    done=True,
                )
            ],
        ]
    )
    agent = Agent(provider=provider, tools={"read_file": tool}, bus=bus)
    reply = await agent.run("what version is in README")

    assert reply.say == "Version is 0.1.0."
    assert reply.steps == 2
    assert reply.tool_calls == 1
    assert seen == [EventType.TOOL_CALL, EventType.TOOL_RESULT, EventType.REPLY]
    # Second call receives the tool observation message.
    tool_msgs = [m for m in provider.calls[1][0] if m["role"] == "tool"]
    assert tool_msgs == [
        {
            "role": "tool",
            "tool_call_id": "c1",
            "name": "read_file",
            "content": "contents of README: version=0.1.0",
        }
    ]


async def test_agent_enforces_max_15_steps() -> None:
    async def noop(_args: dict[str, Any]) -> str:
        return "ok"

    tool = ToolSpec(
        schema=ToolSchema(name="ping", description="Ping", parameters={"type": "object"}),
        handler=noop,
    )
    infinite_turns = [
        [StreamChunk(tool_calls=(ToolCall(id=f"c{i}", name="ping"),), done=True)] for i in range(20)
    ]
    provider = _FakeProvider(infinite_turns)
    agent = Agent(provider=provider, tools={"ping": tool}, bus=None)

    reply = await agent.run("loop forever")
    assert reply.steps == MAX_STEPS
    assert reply.tool_calls == MAX_STEPS
    assert "15 steps" in reply.say


async def test_ollama_provider_streams_text_and_tool_calls() -> None:
    captured: dict[str, Any] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured["url"] = str(request.url)
        captured["body"] = json.loads(request.content.decode("utf-8"))
        lines = [
            json.dumps({"message": {"content": '{"say": "Hi", '}, "done": False}),
            json.dumps(
                {
                    "message": {
                        "content": '"show": "Hello"}',
                        "tool_calls": [
                            {"function": {"name": "ping", "arguments": {"n": 1}}},
                        ],
                    },
                    "done": True,
                }
            ),
        ]
        return httpx.Response(200, content="\n".join(lines).encode("utf-8"))

    provider = OllamaProvider(
        model="qwen2.5-coder:7b",
        transport=httpx.MockTransport(handler),
    )
    schema = ToolSchema(
        name="ping",
        description="Ping tool",
        parameters={"type": "object", "properties": {"n": {"type": "integer"}}},
    )
    chunks = [c async for c in provider.stream([{"role": "user", "content": "hi"}], tools=[schema])]

    assert captured["url"] == "http://127.0.0.1:11434/api/chat"
    assert captured["body"]["tools"][0]["function"]["name"] == "ping"
    assert "".join(c.text for c in chunks) == '{"say": "Hi", "show": "Hello"}'
    tool_calls = [tc for c in chunks for tc in c.tool_calls]
    assert len(tool_calls) == 1
    assert tool_calls[0].name == "ping"
    assert tool_calls[0].arguments == {"n": 1}


async def test_hf_provider_streams_sse_and_assembles_tool_calls() -> None:
    captured: dict[str, Any] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured["auth"] = request.headers.get("Authorization")
        chunk1 = {
            "choices": [
                {
                    "delta": {
                        "tool_calls": [
                            {
                                "index": 0,
                                "id": "t1",
                                "function": {"name": "read", "arguments": '{"p":'},
                            }
                        ]
                    }
                }
            ]
        }
        chunk2 = {
            "choices": [
                {"delta": {"tool_calls": [{"index": 0, "function": {"arguments": '"a"}'}}]}}
            ]
        }
        sse = "\n".join(
            [
                'data: {"choices":[{"delta":{"content":"Hi "}}]}',
                f"data: {json.dumps(chunk1)}",
                f"data: {json.dumps(chunk2)}",
                "data: [DONE]",
            ]
        )
        return httpx.Response(200, content=sse.encode("utf-8"))

    provider = HFProvider(
        model="Qwen/Qwen2.5-Coder-32B-Instruct",
        token="hf_test_secret",
        transport=httpx.MockTransport(handler),
    )
    chunks = [c async for c in provider.stream([{"role": "user", "content": "go"}])]

    assert captured["auth"] == "Bearer hf_test_secret"
    assert "".join(c.text for c in chunks) == "Hi "
    calls = [tc for c in chunks for tc in c.tool_calls]
    assert len(calls) == 1
    assert calls[0].id == "t1"
    assert calls[0].name == "read"
    assert calls[0].arguments == {"p": "a"}


async def test_hf_provider_requires_token_and_factory_validation() -> None:
    provider = HFProvider(token=None)
    with pytest.raises(ValueError, match="HF_TOKEN"):
        async for _ in provider.stream([{"role": "user", "content": "hi"}]):
            pass

    assert isinstance(create_provider("ollama"), OllamaProvider)
    assert isinstance(create_provider("hf", hf_token="tok"), HFProvider)
    with pytest.raises(ValueError, match="Unknown LLM provider"):
        create_provider("unknown")


async def test_session_integrates_agent_say_and_show_channels() -> None:
    bus = EventBus()
    spoken: list[str] = []
    replies: list[Event] = []

    async def on_speak(text: str) -> bool:
        spoken.append(text)
        return True

    async def on_reply(event: Event) -> None:
        replies.append(event)

    bus.subscribe(EventType.REPLY, on_reply)
    provider = _FakeProvider(
        [
            [
                StreamChunk(
                    text='{"say": "Ready to help.", "show": "Detailed markdown response."}',
                    done=True,
                )
            ]
        ]
    )
    agent = Agent(provider=provider, bus=bus)

    async def respond(text: str) -> str:
        return (await agent.run(text)).say

    session = Session(
        bus=bus, follow_up_s=8.0, chime=lambda: None, on_transcript=respond, on_speak=on_speak
    )
    session.attach()
    try:
        await bus.emit(EventType.WAKE, source="test", model="hey_jarvis")
        await bus.emit(EventType.TRANSCRIPT, source="test", text="hey loupe")
        await asyncio.sleep(0.03)
        assert spoken == ["Ready to help."]
        assert replies[0].payload["show"] == "Detailed markdown response."
        assert session.state == SessionState.LISTENING
    finally:
        session.detach()

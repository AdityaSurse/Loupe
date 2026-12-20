"""Planning, LLM provider adapters, and the Lathe-inspired agent loop."""

from loupe.brain.agent import (
    MAX_STEPS,
    SYSTEM_PROMPT,
    Agent,
    AgentReply,
    ToolHandler,
    ToolSpec,
    parse_agent_reply,
)
from loupe.brain.providers import (
    DEFAULT_HF_BASE_URL,
    DEFAULT_HF_MODEL,
    DEFAULT_OLLAMA_HOST,
    DEFAULT_OLLAMA_MODEL,
    ChatMessage,
    HFProvider,
    LLMProvider,
    OllamaProvider,
    StreamChunk,
    ToolCall,
    ToolSchema,
    create_provider,
)

__all__ = [
    "DEFAULT_HF_BASE_URL",
    "DEFAULT_HF_MODEL",
    "DEFAULT_OLLAMA_HOST",
    "DEFAULT_OLLAMA_MODEL",
    "MAX_STEPS",
    "SYSTEM_PROMPT",
    "Agent",
    "AgentReply",
    "ChatMessage",
    "HFProvider",
    "LLMProvider",
    "OllamaProvider",
    "StreamChunk",
    "ToolCall",
    "ToolHandler",
    "ToolSchema",
    "ToolSpec",
    "create_provider",
    "parse_agent_reply",
]

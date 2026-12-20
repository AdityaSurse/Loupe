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
from loupe.brain.references import (
    RecentContext,
    ResolvedReference,
    SymbolRef,
    format_edit_summary,
    resolve_reference,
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
    "RecentContext",
    "ResolvedReference",
    "StreamChunk",
    "SymbolRef",
    "ToolCall",
    "ToolHandler",
    "ToolSchema",
    "ToolSpec",
    "create_provider",
    "format_edit_summary",
    "parse_agent_reply",
    "resolve_reference",
]

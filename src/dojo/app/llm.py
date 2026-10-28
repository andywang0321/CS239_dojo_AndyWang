"""The model gateway port: a typed conversation in, one completion out.

The gateway owns providers, keys, timeouts and provenance; agents own prompts and context.
A provider failure is a typed `ChatError`, never a crash. `purpose` is the semantic role
the engine is asking for (tutor, teacher, reviewer, auditor), used for budgets, mock
answers and the provenance record; it is never parsed out of a prompt.
"""

from dataclasses import dataclass
from typing import Literal, Protocol

from dojo.domain.ai import Purpose

type ChatRole = Literal["system", "user", "assistant"]


@dataclass(frozen=True, slots=True)
class ChatMessage:
    role: ChatRole
    content: str


@dataclass(frozen=True, slots=True)
class ChatRequest:
    purpose: Purpose
    model: str
    messages: tuple[ChatMessage, ...]
    json: bool = False
    temperature: float = 0.0
    max_tokens: int = 1024
    timeout: float = 60.0


@dataclass(frozen=True, slots=True)
class ChatReply:
    text: str
    provider: str
    model: str
    latency_ms: int
    prompt_tokens: int | None = None
    completion_tokens: int | None = None


class ChatError(Exception):
    """The gateway could not produce a completion."""

    def __init__(self, message: str, *, network: bool = False, status: int | None = None) -> None:
        super().__init__(message)
        self.network = network
        self.status = status


class Chat(Protocol):
    def complete(self, request: ChatRequest) -> ChatReply: ...

"""Per-role gateway budgets, the request built from them, and its prompt fingerprint.

The curriculum owns prompts, hint policy and the model key; the engine owns how long,
how many tokens and how deterministic each role may be. The fingerprint covers the exact
messages sent, so provenance can name the prompt without storing it.
"""

import hashlib
from collections.abc import Mapping, Sequence
from dataclasses import dataclass

from dojo.app.ai.spec import AgentSpec
from dojo.app.llm import ChatMessage, ChatRequest
from dojo.domain.ai import Purpose


@dataclass(frozen=True, slots=True)
class RoleBudget:
    json: bool
    temperature: float
    max_tokens: int
    timeout: float


BUDGETS: Mapping[Purpose, RoleBudget] = {
    "tutor": RoleBudget(json=False, temperature=0.5, max_tokens=1024, timeout=60.0),
    "teacher": RoleBudget(json=False, temperature=0.7, max_tokens=2048, timeout=180.0),
    "reviewer": RoleBudget(json=True, temperature=0.0, max_tokens=4096, timeout=180.0),
    "auditor": RoleBudget(json=True, temperature=0.0, max_tokens=256, timeout=60.0),
}


def request_for(spec: AgentSpec, messages: tuple[ChatMessage, ...]) -> ChatRequest:
    """Build the role's request; purpose, model and messages come from the spec."""
    budget = BUDGETS[spec.purpose]
    return ChatRequest(
        purpose=spec.purpose,
        model=spec.model,
        messages=messages,
        json=budget.json if spec.json is None else spec.json,
        temperature=budget.temperature,
        max_tokens=budget.max_tokens,
        timeout=budget.timeout,
    )


def prompt_sha256(messages: Sequence[ChatMessage]) -> str:
    """A stable SHA-256 of the exact messages sent; role and content are both covered."""
    text = "\n".join(f"{message.role}:{message.content}" for message in messages)
    return hashlib.sha256(text.encode("utf-8")).hexdigest()

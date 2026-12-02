"""Model-call provenance and the semantic purposes the engine asks for.

An AI call is recorded with what was asked, which provider and model answered, and how
long it took. A call is never evidence: it only says how an answer was produced.
"""

from dataclasses import dataclass
from datetime import datetime
from typing import Literal

from dojo.domain.ids import SessionId

type Purpose = Literal["tutor", "teacher", "reviewer", "auditor"]


@dataclass(frozen=True, slots=True)
class AiCall:
    purpose: Purpose
    provider: str
    model: str
    prompt_sha256: str
    latency_ms: int
    prompt_tokens: int | None
    completion_tokens: int | None
    created_at: datetime
    session_id: SessionId | None = None

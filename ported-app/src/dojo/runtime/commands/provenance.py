"""Record one agent reply as an `AiCall` row.

Provenance is not evidence: it says which provider answered, which prompt fingerprint was
sent, what it cost and which session asked. A reply without its fingerprint cannot be
recorded, and a failed call has no reply at all.
"""

from datetime import datetime

from dojo.app.llm import ChatReply
from dojo.app.ports import Repo
from dojo.domain.ai import AiCall, Purpose
from dojo.domain.ids import SessionId


def record(
    repo: Repo,
    session_id: SessionId,
    purpose: Purpose,
    reply: ChatReply | None,
    fingerprint: str | None,
    now: datetime,
) -> None:
    """Store the provenance of a reply that exists; skip a call that never answered."""
    if reply is None or fingerprint is None:
        return
    repo.save_ai_call(
        AiCall(
            purpose=purpose,
            provider=reply.provider,
            model=reply.model,
            prompt_sha256=fingerprint,
            latency_ms=reply.latency_ms,
            prompt_tokens=reply.prompt_tokens,
            completion_tokens=reply.completion_tokens,
            created_at=now,
            session_id=session_id,
        )
    )

"""The post-solve reviewer: strict JSON advice, one call, and no side effects."""

from dataclasses import dataclass

from dojo.app.ai.context import ReviewerView, reviewer_messages
from dojo.app.ai.request import prompt_sha256, request_for
from dojo.app.ai.spec import AgentSpec
from dojo.app.llm import Chat, ChatError, ChatReply
from dojo.protocol.contracts import ReviewResult


@dataclass(frozen=True, slots=True)
class ReviewOutcome:
    """A parsed review, or a typed failure; the caller stores nothing."""

    result: ReviewResult | None
    reply: ChatReply | None
    error: str | None
    prompt_sha256: str | None


def review(spec: AgentSpec, view: ReviewerView, chat: Chat) -> ReviewOutcome:
    """Ask for a structured review; an invalid or failed call is a typed failure."""
    messages = reviewer_messages(spec.system, view)
    fingerprint = prompt_sha256(messages)
    try:
        reply = chat.complete(request_for(spec, messages))
    except ChatError as exc:
        return ReviewOutcome(None, None, f"the reviewer is unavailable: {exc}", None)
    try:
        result = ReviewResult.model_validate_json(reply.text)
    except ValueError as exc:
        return ReviewOutcome(None, reply, f"the review is unusable: {_detail(exc)}", fingerprint)
    return ReviewOutcome(result, reply, None, fingerprint)


def _detail(exc: ValueError) -> str:
    return f"invalid review JSON: {str(exc).splitlines()[0]}"

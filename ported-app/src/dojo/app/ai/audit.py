"""The leak auditor: one strict JSON verdict, one retry, and a fail-closed default."""

from dataclasses import dataclass

from policy_port.adapter import audit_producer

from dojo.app.ai.context import AuditView, audit_messages
from dojo.app.ai.request import prompt_sha256, request_for
from dojo.app.ai.spec import AgentSpec
from dojo.app.llm import Chat, ChatError, ChatReply
from dojo.protocol.contracts import AuditResult


@dataclass(frozen=True, slots=True)
class AuditOutcome:
    """A verdict, or a failure the tutor must treat as a withhold."""

    result: AuditResult | None
    reply: ChatReply | None
    failed: bool
    error: str | None
    prompt_sha256: str | None


@audit_producer
def audit(spec: AgentSpec, view: AuditView, chat: Chat) -> AuditOutcome:
    """Ask for a verdict. An unreadable verdict gets one retry; a failed call does not."""
    reply, result, error, fingerprint = _attempt(spec, view, chat)
    if result is not None:
        return AuditOutcome(result, reply, False, None, fingerprint)
    if reply is None:
        return AuditOutcome(None, None, True, error, None)
    retry_reply, retry_result, retry_error, retry_fingerprint = _attempt(spec, view, chat)
    if retry_result is not None:
        return AuditOutcome(retry_result, retry_reply, False, None, retry_fingerprint)
    if retry_reply is not None:
        return AuditOutcome(None, retry_reply, True, retry_error, retry_fingerprint)
    return AuditOutcome(None, reply, True, retry_error or error, fingerprint)


def _attempt(
    spec: AgentSpec, view: AuditView, chat: Chat
) -> tuple[ChatReply | None, AuditResult | None, str | None, str | None]:
    messages = audit_messages(spec.system, view)
    fingerprint = prompt_sha256(messages)
    try:
        reply = chat.complete(request_for(spec, messages))
    except ChatError as exc:
        return None, None, f"the auditor is unavailable: {exc}", None
    try:
        return reply, _parse(reply.text), None, fingerprint
    except ValueError as exc:
        return reply, None, f"the auditor's verdict is unusable: {exc}", fingerprint


def _parse(text: str) -> AuditResult:
    try:
        result = AuditResult.model_validate_json(text)
    except ValueError as exc:
        raise ValueError(f"invalid audit JSON: {_detail(exc)}") from None
    if result.verdict == "revise" and not (result.revised or "").strip():
        raise ValueError("a revise verdict must include revised text")
    return result


def _detail(exc: ValueError) -> str:
    return str(exc).splitlines()[0]

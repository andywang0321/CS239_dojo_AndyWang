"""Answer an in-solve question at the current hint level, guarded by the leak auditor."""

from dataclasses import dataclass

from policy_port.adapter import tutor_producer

from dojo.app.ai.audit import AuditOutcome, audit
from dojo.app.ai.context import AuditView, TutorView, tutor_messages
from dojo.app.ai.request import prompt_sha256, request_for
from dojo.app.ai.spec import AgentSpec
from dojo.app.llm import Chat, ChatError, ChatReply
from dojo.domain.hints import HintLevel, advance, level_for


@dataclass(frozen=True, slots=True)
class TutorResult:
    """The answer to show and the level to persist; a withheld answer keeps the level."""

    text: str
    delivered: bool
    level: int
    next_level: int
    audit_failed: bool
    reason: str
    tutor_reply: ChatReply | None
    audit_reply: ChatReply | None
    tutor_prompt_sha256: str | None
    audit_prompt_sha256: str | None


@tutor_producer
def ask(tutor_spec: AgentSpec, audit_spec: AgentSpec, view: TutorView, chat: Chat) -> TutorResult:
    """Call the tutor, audit the candidate, and decide what the student may see."""
    policy = tutor_spec.hint_policy
    if policy is None:
        return _withheld(view.level, view.level, "no hint policy is configured", audit_failed=False)
    level = level_for(policy, view.level, view.question)
    hint = policy.at(level)
    messages = tutor_messages(tutor_spec.system, view, hint)
    fingerprint = prompt_sha256(messages)
    try:
        reply = chat.complete(request_for(tutor_spec, messages))
    except ChatError as exc:
        return _withheld(view.level, level, f"the tutor is unavailable: {exc}", audit_failed=False)
    candidate = reply.text.strip()
    if not candidate:
        return _withheld(
            view.level,
            level,
            "the tutor returned an empty answer",
            audit_failed=False,
            tutor_reply=reply,
            fingerprint=fingerprint,
        )
    outcome = audit(audit_spec, _audit_view(view, candidate, hint), chat)
    if outcome.result is None:
        reason = f"leak check failed: {outcome.error or 'the auditor returned no verdict'}"
        return _withheld(
            view.level,
            level,
            reason,
            audit_failed=True,
            tutor_reply=reply,
            fingerprint=fingerprint,
            outcome=outcome,
        )
    verdict = outcome.result
    if verdict.verdict == "block":
        return _withheld(
            view.level,
            level,
            verdict.reason or "the leak check withheld this answer",
            audit_failed=False,
            tutor_reply=reply,
            fingerprint=fingerprint,
            outcome=outcome,
        )
    text = (verdict.revised or "").strip() if verdict.verdict == "revise" else candidate
    return TutorResult(
        text=text,
        delivered=True,
        level=level,
        next_level=advance(policy, level, delivered=True),
        audit_failed=False,
        reason=verdict.reason,
        tutor_reply=reply,
        audit_reply=outcome.reply,
        tutor_prompt_sha256=fingerprint,
        audit_prompt_sha256=outcome.prompt_sha256,
    )


def _audit_view(view: TutorView, candidate: str, hint: HintLevel) -> AuditView:
    return AuditView(
        candidate=candidate,
        statement=view.statement,
        files=view.files,
        level_name=hint.name,
        level_may=hint.may,
    )


def _withheld(
    session_level: int,
    level: int,
    reason: str,
    *,
    audit_failed: bool,
    tutor_reply: ChatReply | None = None,
    fingerprint: str | None = None,
    outcome: AuditOutcome | None = None,
) -> TutorResult:
    return TutorResult(
        text="",
        delivered=False,
        level=level,
        next_level=session_level,
        audit_failed=audit_failed,
        reason=reason,
        tutor_reply=tutor_reply,
        audit_reply=outcome.reply if outcome is not None else None,
        tutor_prompt_sha256=fingerprint,
        audit_prompt_sha256=outcome.prompt_sha256 if outcome is not None else None,
    )

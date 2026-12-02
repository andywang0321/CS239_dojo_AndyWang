"""The post-submit reviewer: structured advice that never changes the outcome.

The attempt, evidence, grade and card are already recorded when this runs. A valid review
is stored once per attempt and rendered; a failure prints one line and stores nothing.
An `a2a` capability sends the same review view to the declared agent over A2A; `llm` and
`default` keep the phase-3 path and `mcp` stays unavailable.
"""

from datetime import UTC, datetime

from dojo.app.a2a import A2AUnavailable, review_request
from dojo.app.ai.context import ReviewerView
from dojo.app.ai.reviewer import review
from dojo.app.ai.spec import AgentUnavailable, resolve_spec
from dojo.app.submit import SubmissionResult
from dojo.domain.ai import AiCall
from dojo.domain.catalog import Agent, Capability, Curriculum
from dojo.domain.learning import Review, SubmissionFile
from dojo.runtime.commands import provenance
from dojo.runtime.compose import Context
from dojo.ui import review as view


def run(context: Context, curriculum: Curriculum, statement: str, result: SubmissionResult) -> None:
    """Review a submitted attempt, advisory only; the grade shown earlier stands."""
    capability = curriculum.capabilities.get("review")
    if capability is not None and capability.impl == "a2a":
        _a2a(context, curriculum, capability, statement, result)
        return
    _llm(context, curriculum, statement, result)


def _llm(
    context: Context, curriculum: Curriculum, statement: str, result: SubmissionResult
) -> None:
    try:
        spec = resolve_spec(curriculum, "review", context.settings)
    except AgentUnavailable as exc:
        view.unavailable(str(exc))
        return
    files = _files(context, result)
    if files is None:
        return
    outcome = review(spec, _view(statement, files, result), context.chat)
    if outcome.result is None:
        view.unavailable(outcome.error or "the reviewer returned no result")
        return
    now = datetime.now(UTC)
    context.repo.save_review(
        result.attempt.id,
        Review(agent="reviewer", content=outcome.result.model_dump_json(), created_at=now),
    )
    provenance.record(
        context.repo, result.session.id, "reviewer", outcome.reply, outcome.prompt_sha256, now
    )
    view.review(outcome.result)


def _a2a(
    context: Context,
    curriculum: Curriculum,
    capability: Capability,
    statement: str,
    result: SubmissionResult,
) -> None:
    try:
        agent, skill = _target(curriculum, capability)
    except A2AUnavailable as exc:
        view.unavailable(str(exc))
        return
    problem = context.agent_host.ensure(curriculum)
    if problem is not None:
        view.unavailable(problem)
        return
    files = _files(context, result)
    if files is None:
        return
    request = review_request(curriculum.id, result.attempt.item, _view(statement, files, result))
    outcome = context.a2a.review(agent, skill, request)
    parsed, fingerprint = outcome.result, outcome.prompt_sha256
    if parsed is None or fingerprint is None:
        view.unavailable(outcome.error or "the reviewer returned no result")
        return
    now = datetime.now(UTC)
    label = f"{agent.id}/{skill}"
    context.repo.save_review(
        result.attempt.id,
        Review(agent=label, content=parsed.model_dump_json(), created_at=now),
    )
    context.repo.save_ai_call(
        AiCall(
            purpose="reviewer",
            provider="a2a",
            model=label,
            prompt_sha256=fingerprint,
            latency_ms=outcome.latency_ms,
            prompt_tokens=None,
            completion_tokens=None,
            created_at=now,
            session_id=result.session.id,
        )
    )
    view.review(parsed)


def _view(
    statement: str, files: tuple[SubmissionFile, ...], result: SubmissionResult
) -> ReviewerView:
    return ReviewerView(
        statement=statement,
        files=files,
        evidence=result.evidence,
        grade=result.grade,
        claims=result.attempt.claims,
    )


def _files(context: Context, result: SubmissionResult) -> tuple[SubmissionFile, ...] | None:
    workspace = result.session.workspace
    if workspace is None:
        view.unavailable("the submitted workspace is not available")
        return None
    return context.workspace.snapshot(workspace).files


def _target(curriculum: Curriculum, capability: Capability) -> tuple[Agent, str]:
    agent = curriculum.agents.get(capability.agent or "")
    if agent is None:
        raise A2AUnavailable(f"the review capability names unknown agent {capability.agent!r}")
    if capability.skill is None:
        raise A2AUnavailable("the review capability declares no skill")
    return agent, capability.skill

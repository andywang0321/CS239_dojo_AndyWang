"""The in-solve tutor: resolve the roles, build the view, ask, persist and render.

The tutor sees the statement, the workspace, the last check output, prior turns and the
question. Evidence never reaches this path. A withheld answer keeps the session's hint
level; a delivered answer advances it and is stored as a tutor turn.
"""

from dataclasses import replace
from datetime import UTC, datetime

from dojo.app.ai.context import TutorView
from dojo.app.ai.spec import AgentSpec, AgentUnavailable, resolve_spec
from dojo.app.ai.tutor import ask as ask_tutor
from dojo.domain.catalog import Curriculum
from dojo.domain.learning import Session, Turn
from dojo.runtime.commands import provenance
from dojo.runtime.compose import Context
from dojo.ui import agent as view


def ask(
    context: Context, curriculum: Curriculum, session: Session, statement: str, question: str
) -> Session:
    """Answer one free-text question and return the session with its level persisted."""
    specs = _specs(context, curriculum)
    if specs is None:
        return session
    tutor_spec, audit_spec = specs
    if session.workspace is None:
        raise ValueError("a practice session must have a workspace")
    snapshot = context.workspace.snapshot(session.workspace)
    result = ask_tutor(
        tutor_spec,
        audit_spec,
        TutorView(
            statement=statement,
            files=snapshot.files,
            check_output=session.check_output,
            turns=tuple(context.repo.turns(session.id)),
            question=question,
            level=session.hint_level,
        ),
        context.chat,
    )
    now = datetime.now(UTC)
    context.repo.save_turn(session.id, Turn(role="student", content=question, created_at=now))
    provenance.record(
        context.repo, session.id, "tutor", result.tutor_reply, result.tutor_prompt_sha256, now
    )
    provenance.record(
        context.repo, session.id, "auditor", result.audit_reply, result.audit_prompt_sha256, now
    )
    if not result.delivered:
        view.withheld(result.reason, audit_failed=result.audit_failed)
        return session
    context.repo.save_turn(
        session.id, Turn(role="tutor", content=result.text, created_at=datetime.now(UTC))
    )
    advanced = replace(session, hint_level=result.next_level)
    context.repo.save_session(advanced)
    view.answer(result.text, result.level, _level_name(tutor_spec, result.level))
    return advanced


def _specs(context: Context, curriculum: Curriculum) -> tuple[AgentSpec, AgentSpec] | None:
    try:
        tutor = resolve_spec(curriculum, "assist", context.settings)
        auditor = resolve_spec(curriculum, "audit", context.settings)
    except AgentUnavailable as exc:
        view.ai_unavailable(str(exc))
        return None
    return tutor, auditor


def _level_name(spec: AgentSpec, level: int) -> str:
    policy = spec.hint_policy
    return "" if policy is None else policy.at(level).name

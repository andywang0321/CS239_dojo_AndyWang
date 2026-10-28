"""The post-solve discussion: the reviewer answers follow-ups, without an audit."""

from datetime import UTC, datetime

from dojo.app.ai.discussion import discuss, resolve_discussion_spec
from dojo.app.ai.discussion_context import DiscussionView
from dojo.app.ai.spec import AgentUnavailable
from dojo.domain.catalog import Curriculum
from dojo.domain.history import DiscussionTurn
from dojo.domain.learning import Session
from dojo.runtime.commands import provenance
from dojo.runtime.compose import Context
from dojo.ui import agent as view


def ask(context: Context, curriculum: Curriculum, session: Session, question: str) -> None:
    """One reviewer answer; the question and answer are stored in the discussion transcript."""
    detail = context.repo.latest_attempt(session.id)
    if detail is None:
        view.discussion_failed("there is no submitted attempt to discuss")
        return
    try:
        spec = resolve_discussion_spec(curriculum, context.settings)
    except AgentUnavailable as exc:
        view.discussion_failed(str(exc))
        return
    now = datetime.now(UTC)
    turns = context.repo.discussion_turns(session.id)
    context.repo.save_discussion_turn(
        session.id, DiscussionTurn(role="student", content=question, created_at=now)
    )
    review = "(no review was stored)" if detail.review is None else detail.review.content
    outcome = discuss(
        spec,
        DiscussionView(
            statement=_statement(context, curriculum, detail.session),
            files=detail.files,
            evidence=detail.evidence,
            grade=detail.attempt.grade,
            claims=detail.attempt.claims,
            review=review,
            turns=tuple(turns),
            question=question,
        ),
        context.chat,
    )
    if outcome.reply is None or outcome.prompt_sha256 is None:
        view.discussion_failed(outcome.error or "the reviewer returned no answer")
        return
    provenance.record(
        context.repo,
        session.id,
        "reviewer",
        outcome.reply,
        outcome.prompt_sha256,
        now,
    )
    context.repo.save_discussion_turn(
        session.id,
        DiscussionTurn(role="reviewer", content=outcome.text, created_at=datetime.now(UTC)),
    )
    view.discussion_answer(outcome.text)


def _statement(context: Context, curriculum: Curriculum, session: Session) -> str:
    item = next((entry for entry in curriculum.items if entry.id == session.item), None)
    return "" if item is None else item.statement.read_text(encoding="utf-8")

"""The post-submit reviewer: structured advice that never changes the outcome.

The attempt, evidence, grade and card are already recorded when this runs. A valid review
is stored once per attempt and rendered; a failure prints one line and stores nothing.
"""

from datetime import UTC, datetime

from dojo.app.ai.context import ReviewerView
from dojo.app.ai.reviewer import review
from dojo.app.ai.spec import AgentUnavailable, resolve_spec
from dojo.app.submit import SubmissionResult
from dojo.domain.catalog import Curriculum
from dojo.domain.learning import Review
from dojo.runtime.commands import provenance
from dojo.runtime.compose import Context
from dojo.ui import review as view


def run(context: Context, curriculum: Curriculum, statement: str, result: SubmissionResult) -> None:
    """Review a submitted attempt, advisory only; the grade shown earlier stands."""
    try:
        spec = resolve_spec(curriculum, "review", context.settings)
    except AgentUnavailable as exc:
        view.unavailable(str(exc))
        return
    workspace = result.session.workspace
    if workspace is None:
        view.unavailable("the submitted workspace is not available")
        return
    snapshot = context.workspace.snapshot(workspace)
    outcome = review(
        spec,
        ReviewerView(
            statement=statement,
            files=snapshot.files,
            evidence=result.evidence,
            grade=result.grade,
            claims=result.attempt.claims,
        ),
        context.chat,
    )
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

"""Submit a session; a broken evaluator becomes error evidence, never a crash."""

import uuid
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, replace
from datetime import datetime

from dojo.app.ports import Assessor, Repo, Workspace
from dojo.domain.catalog import Curriculum, Evaluator, Item
from dojo.domain.evidence import grade_from_evidence
from dojo.domain.ids import AttemptKind, Grade, Outcome, Phase, Status
from dojo.domain.learning import Attempt, Card, Evidence, Session
from dojo.domain.schedule import new_card, review
from dojo.protocol.contracts import AssessmentRequest, AssessmentResult
from dojo.protocol.contracts import SubmissionFile as ContractFile

_OUTCOME_BY_GRADE: dict[Grade | None, Outcome] = {
    None: Outcome.UNRESOLVED,
    1: Outcome.FAIL,
    2: Outcome.PARTIAL,
    3: Outcome.PASS,
    4: Outcome.PASS,
}


@dataclass(frozen=True, slots=True)
class SubmissionResult:
    session: Session
    attempt: Attempt
    evidence: tuple[Evidence, ...]
    card: Card | None
    grade: Grade | None
    outcome: Outcome
    skipped: tuple[str, ...]


def submit(
    session: Session,
    curriculum: Curriculum,
    item: Item,
    workspace: Workspace,
    assessor: Assessor,
    repo: Repo,
    now: datetime,
    *,
    claims: Mapping[str, str] | None = None,
) -> SubmissionResult:
    """Assess the current workspace and commit the attempt in one repository write."""
    if session.workspace is None:
        raise ValueError("cannot submit a session without a workspace")
    snapshot = workspace.snapshot(session.workspace)
    by_id = {evaluator.id: evaluator for evaluator in curriculum.evaluators}
    evaluators = tuple(by_id[eid] for eid in item.evaluators if eid in by_id)
    request = AssessmentRequest(
        curriculum=curriculum.id,
        item=item.id,
        files=tuple(ContractFile(path=file.path, content=file.content) for file in snapshot.files),
        claims=dict(claims or {}),
    )
    results = _assess(assessor, curriculum, request, evaluators)
    evidence = tuple(
        _evidence(evaluator, result, now)
        for evaluator, result in zip(evaluators, results, strict=True)
    )
    required = tuple(evaluator.id for evaluator in evaluators if evaluator.required)
    grade = grade_from_evidence(evidence, required)
    outcome = _OUTCOME_BY_GRADE[grade]
    card = _card(repo, curriculum, item, session.kind, grade, now)
    revision = repo.attempt_count(session.id) + 1
    attempt = Attempt(
        id=uuid.uuid4().hex,
        session=session.id,
        curriculum=curriculum.id,
        item=item.id,
        kind=session.kind,
        revision=revision,
        submitted_at=now,
        duration_seconds=max(0.0, (now - session.started_at).total_seconds()),
        hint_count=sum(1 for turn in repo.turns(session.id) if turn.role == "student"),
        grade=grade,
        outcome=outcome,
        claims=dict(claims or {}),
    )
    completed = replace(session, phase=Phase.POST_SOLVE, status=Status.COMPLETED, ended_at=now)
    repo.save_submission(completed, attempt, snapshot.files, evidence, card)
    return SubmissionResult(
        session=completed,
        attempt=attempt,
        evidence=evidence,
        card=card,
        grade=grade,
        outcome=outcome,
        skipped=snapshot.skipped,
    )


def _assess(
    assessor: Assessor,
    curriculum: Curriculum,
    request: AssessmentRequest,
    evaluators: Sequence[Evaluator],
) -> list[AssessmentResult]:
    try:
        results = list(assessor.assess(curriculum, request, evaluators))
    except Exception as exc:  # the session must survive a broken evaluator
        return [_error(evaluator, f"assessment failed: {exc}") for evaluator in evaluators]
    if len(results) == len(evaluators):
        return results
    problem = f"expected {len(evaluators)} results, got {len(results)}"
    return [_error(evaluator, problem) for evaluator in evaluators]


def _error(evaluator: Evaluator, message: str) -> AssessmentResult:
    return AssessmentResult(
        outcome="error",
        score=None,
        summary=message,
        details={"evaluator": evaluator.id, "error": message},
    )


def _evidence(evaluator: Evaluator, result: AssessmentResult, now: datetime) -> Evidence:
    return Evidence(
        evaluator=evaluator.id,
        assurance=evaluator.assurance,
        outcome=Outcome(result.outcome),
        score=result.score,
        summary=result.summary,
        details=result.details,
        produced_at=now,
    )


def _card(
    repo: Repo,
    curriculum: Curriculum,
    item: Item,
    kind: AttemptKind,
    grade: Grade | None,
    now: datetime,
) -> Card | None:
    existing = next((card for card in repo.cards(curriculum.id) if card.item == item.id), None)
    if existing is not None:
        return existing if grade is None else review(existing, grade, now)
    if grade is None:
        return None
    if kind == AttemptKind.WARMUP or (kind == AttemptKind.SOLVE and grade >= 3):
        return new_card(curriculum.id, item.id, grade, now)
    return None

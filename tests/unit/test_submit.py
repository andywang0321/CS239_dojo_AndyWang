"""The submit use case: assessment, evidence, grading, cards and one repository write."""

import uuid
from collections.abc import Sequence
from dataclasses import dataclass, replace
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from dojo.app.ports import CommandResult, Snapshot
from dojo.app.submit import SubmissionResult, submit
from dojo.domain.ai import AiCall
from dojo.domain.catalog import Curriculum, Display, Evaluator, Item, Topic
from dojo.domain.history import AttemptDetail, DiscussionTurn, SnapshotRecord
from dojo.domain.ids import (
    Assurance,
    AttemptId,
    AttemptKind,
    CurriculumId,
    EvaluatorId,
    Outcome,
    Phase,
    SessionId,
    SessionMode,
    Status,
)
from dojo.domain.learning import (
    Attempt,
    Card,
    CurriculumRecord,
    Evidence,
    Review,
    Session,
    SessionRecord,
    SubmissionFile,
    Turn,
)
from dojo.domain.schedule import review
from dojo.protocol.contracts import (
    AssessmentRequest,
    AssessmentResult,
    OutcomeName,
)
from dojo.protocol.contracts import SubmissionFile as ContractFile

NOW = datetime(2026, 10, 27, 9, 30, tzinfo=UTC)
STARTED_AT = datetime(2026, 10, 27, 9, 0, tzinfo=UTC)
PAST = NOW - timedelta(days=1)
CURRICULUM: CurriculumId = "example"
WORKSPACE = Path("/workbench/example/shout/session-1")
SOLUTION = "def shout(text):\n    return text.upper()\n"
SNAPSHOT = Snapshot(files=(SubmissionFile(path="solution.py", content=SOLUTION),), skipped=())


@dataclass(frozen=True, slots=True)
class SubmissionWrite:
    session: Session
    attempt: Attempt
    files: tuple[SubmissionFile, ...]
    evidence: tuple[Evidence, ...]
    card: Card | None


class FakeRepo:
    """An in-memory `Repo`: cards are read, the one submission write is recorded."""

    def __init__(self, *, cards: Sequence[Card] = (), turns: Sequence[Turn] = ()) -> None:
        self.card_list = list(cards)
        self.turn_list = list(turns)
        self.writes: list[SubmissionWrite] = []

    def save_curriculum(self, curriculum: Curriculum) -> None:
        raise NotImplementedError

    def set_enrolled(self, curriculum_id: CurriculumId, enrolled: bool) -> None:
        raise NotImplementedError

    def curricula(self) -> list[CurriculumRecord]:
        raise NotImplementedError

    def curriculum(self, curriculum_id: CurriculumId) -> Curriculum | None:
        raise NotImplementedError

    def cards(self, curriculum_id: CurriculumId) -> list[Card]:
        return [card for card in self.card_list if card.curriculum == curriculum_id]

    def save_card(self, card: Card) -> None:
        raise NotImplementedError

    def history(self, limit: int | None) -> list[SessionRecord]:
        raise NotImplementedError

    def attempt_count(self, session_id: SessionId) -> int:
        return 0

    def attempt_detail_at(self, ordinal: int) -> AttemptDetail | None:
        raise NotImplementedError

    def latest_attempt(self, session_id: SessionId) -> AttemptDetail | None:
        raise NotImplementedError

    def save_snapshot(
        self,
        session_id: SessionId,
        mode: SessionMode,
        reason: str,
        files: Sequence[SubmissionFile],
        created_at: datetime,
    ) -> None:
        pass

    def snapshots(self, session_id: SessionId) -> list[SnapshotRecord]:
        return []

    def save_discussion_turn(self, session_id: SessionId, turn: DiscussionTurn) -> None:
        pass

    def discussion_turns(self, session_id: SessionId) -> list[DiscussionTurn]:
        return []

    def save_session(self, session: Session) -> None:
        raise NotImplementedError

    def active_session(self, curriculum_id: CurriculumId) -> Session | None:
        raise NotImplementedError

    def save_submission(
        self,
        session: Session,
        attempt: Attempt,
        files: Sequence[SubmissionFile],
        evidence: Sequence[Evidence],
        card: Card | None,
    ) -> None:
        self.writes.append(
            SubmissionWrite(
                session=session,
                attempt=attempt,
                files=tuple(files),
                evidence=tuple(evidence),
                card=card,
            )
        )

    def save_turn(self, session_id: str, turn: Turn) -> None:
        raise NotImplementedError

    def turns(self, session_id: str) -> list[Turn]:
        return self.turn_list

    def save_ai_call(self, call: AiCall) -> None:
        raise NotImplementedError

    def save_review(self, attempt_id: AttemptId, review: Review) -> None:
        raise NotImplementedError


class FakeWorkspace:
    """A `Workspace` double returning a fixed snapshot."""

    def __init__(self, snapshot: Snapshot | None = None) -> None:
        self.snapshot_result = snapshot or SNAPSHOT
        self.snapshotted: list[Path] = []

    def create(self, curriculum: Curriculum, item: Item, session_id: str) -> Path:
        raise NotImplementedError

    def exists(self, path: Path) -> bool:
        raise NotImplementedError

    def snapshot(self, root: Path) -> Snapshot:
        self.snapshotted.append(root)
        return self.snapshot_result

    def run(self, root: Path, argv: Sequence[str], timeout: float) -> CommandResult:
        raise NotImplementedError


class FakeAssessor:
    """An `Assessor` double returning fixed results, or raising a fixed error."""

    def __init__(
        self,
        results: Sequence[AssessmentResult] | None = None,
        error: Exception | None = None,
    ) -> None:
        self.results = list(results or [])
        self.error = error
        self.calls: list[tuple[Curriculum, AssessmentRequest, tuple[Evaluator, ...]]] = []

    def assess(
        self,
        curriculum: Curriculum,
        request: AssessmentRequest,
        evaluators: Sequence[Evaluator],
    ) -> list[AssessmentResult]:
        self.calls.append((curriculum, request, tuple(evaluators)))
        if self.error is not None:
            raise self.error
        return self.results


def _evaluator(
    evaluator_id: EvaluatorId,
    *,
    assurance: Assurance = Assurance.MACHINE,
    required: bool = True,
) -> Evaluator:
    return Evaluator(
        id=evaluator_id,
        tool=f"assess.{evaluator_id}",
        assurance=assurance,
        required=required,
        timeout_seconds=30.0,
    )


def _item(evaluators: tuple[EvaluatorId, ...]) -> Item:
    return Item(
        id="shout",
        topic="basics",
        title="Shout",
        difficulty="intro",
        position=0,
        external_id=None,
        retired=False,
        statement=Path("content/shout/statement.md"),
        workspace=Path("content/shout/workspace"),
        check=("python", "check.py"),
        evaluators=evaluators,
        claims=(),
    )


def _curriculum(
    evaluators: tuple[Evaluator, ...] | None = None,
    item_evaluators: tuple[EvaluatorId, ...] | None = None,
) -> Curriculum:
    declared = evaluators if evaluators is not None else (_evaluator("visible"),)
    order = item_evaluators if item_evaluators is not None else tuple(e.id for e in declared)
    return Curriculum(
        id=CURRICULUM,
        title="Example",
        version="0.1.0",
        source="local",
        license="CC0-1.0",
        root=Path("/curriculum"),
        manifest_hash="0" * 64,
        topics=(Topic(id="basics", title="Basics", summary="", prereqs=(), position=0),),
        items=(_item(order),),
        evaluators=declared,
        display=Display(topic="Module", item="Exercise", outline="Path"),
        server=None,
        capabilities={},
        contracts=(),
    )


def _session(
    kind: AttemptKind = AttemptKind.SOLVE,
    workspace: Path | None = WORKSPACE,
) -> Session:
    return Session(
        id="session-1",
        curriculum=CURRICULUM,
        item="shout",
        kind=kind,
        phase=Phase.SOLVING,
        started_at=STARTED_AT,
        ended_at=None,
        status=Status.ACTIVE,
        workspace=workspace,
    )


def _card(item: str = "shout") -> Card:
    return Card(
        curriculum=CURRICULUM,
        item=item,
        stability=2.4,
        difficulty=4.93,
        reps=1,
        lapses=0,
        due_at=PAST,
        last_review_at=PAST - timedelta(days=2),
        created_at=PAST - timedelta(days=2),
    )


def _result(
    outcome: OutcomeName = "pass",
    score: float | None = 1.0,
    summary: str = "5/5 cases",
    details: dict[str, object] | None = None,
) -> AssessmentResult:
    return AssessmentResult(
        outcome=outcome,
        score=score,
        summary=summary,
        details=details if details is not None else {"passed": 5, "total": 5},
    )


def _submit(
    results: Sequence[AssessmentResult] | None = None,
    *,
    repo: FakeRepo | None = None,
    session: Session | None = None,
    curriculum: Curriculum | None = None,
    assessor: FakeAssessor | None = None,
    workspace: FakeWorkspace | None = None,
    claims: dict[str, str] | None = None,
) -> tuple[SubmissionResult, FakeRepo, FakeAssessor, FakeWorkspace]:
    review_curriculum = curriculum or _curriculum()
    review_repo = repo or FakeRepo()
    review_assessor = assessor or FakeAssessor(results if results is not None else [_result()])
    review_workspace = workspace or FakeWorkspace()
    result = submit(
        session or _session(),
        review_curriculum,
        review_curriculum.items[0],
        review_workspace,
        review_assessor,
        review_repo,
        NOW,
        claims=claims,
    )
    return result, review_repo, review_assessor, review_workspace


def test_hint_count_counts_only_student_turns() -> None:
    repo = FakeRepo(
        turns=(
            Turn("student", "why does this work?", NOW),
            Turn("tutor", "what did you try?", NOW),
            Turn("student", "and this case?", NOW),
        )
    )

    result, *_ = _submit(repo=repo)

    assert result.attempt.hint_count == 2


def test_a_passing_solve_creates_a_card_and_records_one_exact_write() -> None:
    result, repo, assessor, workspace = _submit()

    assert result.grade == 3
    assert result.outcome is Outcome.PASS
    assert result.session == replace(
        _session(), phase=Phase.POST_SOLVE, status=Status.COMPLETED, ended_at=NOW
    )
    assert uuid.UUID(result.attempt.id)
    assert result.attempt.session == "session-1"
    assert result.attempt.curriculum == CURRICULUM
    assert result.attempt.item == "shout"
    assert result.attempt.kind is AttemptKind.SOLVE
    assert result.attempt.revision == 1
    assert result.attempt.submitted_at == NOW
    assert result.attempt.duration_seconds == 1800.0
    assert result.attempt.hint_count == 0
    assert result.attempt.grade == 3
    assert result.attempt.outcome is Outcome.PASS
    assert result.attempt.claims == {}
    assert result.evidence == (
        Evidence(
            evaluator="visible",
            assurance=Assurance.MACHINE,
            outcome=Outcome.PASS,
            score=1.0,
            summary="5/5 cases",
            details={"passed": 5, "total": 5},
            produced_at=NOW,
        ),
    )
    assert result.card is not None
    assert result.card.item == "shout"
    assert result.card.reps == 1
    assert result.card.lapses == 0
    assert result.card.created_at == NOW
    assert result.card.last_review_at == NOW
    assert result.card.due_at > NOW
    assert result.skipped == ()
    assert workspace.snapshotted == [WORKSPACE]
    _, request, evaluators = assessor.calls[0]
    assert request.curriculum == CURRICULUM
    assert request.item == "shout"
    assert request.files == (ContractFile(path="solution.py", content=SOLUTION),)
    assert request.claims == {}
    assert evaluators == _curriculum().evaluators
    assert repo.writes == [
        SubmissionWrite(
            session=result.session,
            attempt=result.attempt,
            files=SNAPSHOT.files,
            evidence=result.evidence,
            card=result.card,
        )
    ]


def test_a_partial_solve_is_graded_two_and_creates_no_card() -> None:
    result, repo, _, _ = _submit([_result("partial", score=0.5, summary="3/5 cases")])

    assert result.grade == 2
    assert result.outcome is Outcome.PARTIAL
    assert result.card is None
    assert repo.writes[0].card is None
    assert repo.writes[0].attempt.grade == 2


def test_a_failing_solve_records_an_attempt_without_a_card() -> None:
    result, repo, _, _ = _submit([_result("fail", score=0.0, summary="0/5 cases")])

    assert result.grade == 1
    assert result.outcome is Outcome.FAIL
    assert result.card is None
    assert repo.writes[0].card is None
    assert repo.writes[0].attempt.outcome is Outcome.FAIL


def test_an_assessor_failure_becomes_error_evidence_and_no_card() -> None:
    error = RuntimeError("server died")
    assessor = FakeAssessor(error=error)

    result, repo, _, _ = _submit(assessor=assessor)

    assert result.grade is None
    assert result.outcome is Outcome.UNRESOLVED
    assert result.card is None
    [evidence] = result.evidence
    assert evidence.evaluator == "visible"
    assert evidence.assurance is Assurance.MACHINE
    assert evidence.outcome is Outcome.ERROR
    assert "server died" in evidence.summary
    assert evidence.produced_at == NOW
    assert repo.writes[0].attempt.grade is None
    assert repo.writes[0].attempt.outcome is Outcome.UNRESOLVED
    assert repo.writes[0].card is None


def test_a_wrong_result_count_becomes_error_evidence() -> None:
    result, _, _, _ = _submit(assessor=FakeAssessor(results=[]))

    assert result.grade is None
    assert result.outcome is Outcome.UNRESOLVED
    [evidence] = result.evidence
    assert evidence.outcome is Outcome.ERROR
    assert "expected 1 results, got 0" in evidence.summary


def test_a_passing_warmup_reviews_the_existing_card() -> None:
    existing = _card()
    repo = FakeRepo(cards=[existing])

    result, repo, _, _ = _submit(repo=repo, session=_session(AttemptKind.WARMUP))

    assert result.grade == 3
    assert result.card == review(existing, 3, NOW)
    assert result.card is not None
    assert result.card.reps == 2
    assert result.card.lapses == 0
    assert result.attempt.kind is AttemptKind.WARMUP
    assert repo.writes[0].card == result.card


def test_a_failing_warmup_lapses_the_existing_card() -> None:
    existing = _card()
    repo = FakeRepo(cards=[existing])

    result, repo, _, _ = _submit(
        [_result("fail", 0.0, "0/5 cases")],
        repo=repo,
        session=_session(AttemptKind.WARMUP),
    )

    assert result.grade == 1
    assert result.card == review(existing, 1, NOW)
    assert result.card is not None
    assert result.card.lapses == 1
    assert result.card.reps == 2
    assert result.card.due_at > NOW
    assert repo.writes[0].card == result.card


@pytest.mark.parametrize("optional_outcome", ["fail", "error"])
def test_an_optional_evaluator_does_not_block_a_pass(optional_outcome: OutcomeName) -> None:
    visible = _evaluator("visible")
    style = _evaluator("style", assurance=Assurance.JUDGED, required=False)
    curriculum = _curriculum((visible, style))
    assessor = FakeAssessor(
        [
            _result("pass", 1.0, "5/5 cases"),
            _result(optional_outcome, 0.0, "cramped"),
        ]
    )

    result, _, _, _ = _submit(
        assessor=assessor,
        curriculum=curriculum,
        repo=FakeRepo(),
    )

    assert result.grade == 3
    assert result.outcome is Outcome.PASS
    assert result.card is not None
    assert result.evidence[1].assurance is Assurance.JUDGED
    assert result.evidence[1].outcome is Outcome(optional_outcome)


def test_an_unresolved_submission_leaves_an_existing_card_unchanged() -> None:
    existing = _card()
    repo = FakeRepo(cards=[existing])

    result, repo, _, _ = _submit(assessor=FakeAssessor(error=RuntimeError("boom")), repo=repo)

    assert result.grade is None
    assert result.card is existing
    assert result.attempt.grade is None
    assert repo.writes[0].card is existing


def test_skipped_files_are_returned_and_not_assessed() -> None:
    snapshot = Snapshot(
        files=(SubmissionFile(path="solution.py", content=SOLUTION),),
        skipped=("assets/logo.png",),
    )
    workspace = FakeWorkspace(snapshot)

    result, repo, assessor, _ = _submit(workspace=workspace)

    assert result.skipped == ("assets/logo.png",)
    assert assessor.calls[0][1].files == (ContractFile(path="solution.py", content=SOLUTION),)
    assert repo.writes[0].files == snapshot.files


def test_a_session_without_a_workspace_cannot_be_submitted() -> None:
    session = _session(workspace=None)
    repo = FakeRepo()
    assessor = FakeAssessor([_result()])
    workspace = FakeWorkspace()

    with pytest.raises(ValueError, match="workspace"):
        submit(session, _curriculum(), _curriculum().items[0], workspace, assessor, repo, NOW)

    assert assessor.calls == []
    assert repo.writes == []
    assert workspace.snapshotted == []


def test_claims_reach_the_assessor_and_the_recorded_attempt() -> None:
    claims = {"time_complexity": "O(n)", "space_complexity": "O(1)"}

    result, _, assessor, _ = _submit(claims=claims)

    assert result.attempt.claims == claims
    assert assessor.calls[0][1].claims == claims

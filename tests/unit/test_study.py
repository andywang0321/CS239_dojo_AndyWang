"""The session use cases: start, resume, record a check and abandon."""

import uuid
from collections.abc import Sequence
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from pathlib import Path

from dojo.app.ports import CommandResult, Snapshot
from dojo.app.study import abandon, record_check, start_or_resume
from dojo.domain.ai import AiCall
from dojo.domain.catalog import Curriculum, Display, Item, Topic
from dojo.domain.history import AttemptDetail, DiscussionTurn, SnapshotRecord
from dojo.domain.ids import (
    AttemptId,
    AttemptKind,
    CurriculumId,
    ItemId,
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

NOW = datetime(2026, 10, 27, 9, 0, tzinfo=UTC)
FUTURE = NOW + timedelta(days=2)
CURRICULUM: CurriculumId = "example"
WORKSPACE = Path("/workbench/example/shout/session-1")


class FakeRepo:
    """An in-memory `Repo`: sessions and cards are recorded, the rest is unused."""

    def __init__(self, *, active: Session | None = None, cards: Sequence[Card] = ()) -> None:
        self.active = active
        self.card_list = list(cards)
        self.saved: list[Session] = []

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
        self.saved.append(session)
        self.active = session if session.status is Status.ACTIVE else None

    def active_session(self, curriculum_id: CurriculumId) -> Session | None:
        if self.active is not None and self.active.curriculum == curriculum_id:
            return self.active
        return None

    def save_submission(
        self,
        session: Session,
        attempt: Attempt,
        files: Sequence[SubmissionFile],
        evidence: Sequence[Evidence],
        card: Card | None,
    ) -> None:
        raise NotImplementedError

    def save_turn(self, session_id: SessionId, turn: Turn) -> None:
        raise NotImplementedError

    def turns(self, session_id: SessionId) -> list[Turn]:
        return []

    def save_ai_call(self, call: AiCall) -> None:
        raise NotImplementedError

    def save_review(self, attempt_id: AttemptId, review: Review) -> None:
        raise NotImplementedError


class FakeWorkspace:
    """A `Workspace` double: creation is recorded and checks return a fixed result."""

    def __init__(
        self,
        *,
        existing: bool = True,
        result: CommandResult | None = None,
        snapshot: Snapshot | None = None,
    ) -> None:
        self.existing = existing
        self.result = result or CommandResult(exit_code=0, stdout="", stderr="", timed_out=False)
        self.snapshot_result = snapshot or Snapshot(files=(), skipped=())
        self.created: list[tuple[Curriculum, Item, SessionId]] = []
        self.checked: list[Path] = []
        self.runs: list[tuple[Path, Sequence[str], float]] = []

    def create(self, curriculum: Curriculum, item: Item, session_id: SessionId) -> Path:
        self.created.append((curriculum, item, session_id))
        return Path("/workbench") / curriculum.id / item.id / session_id

    def exists(self, path: Path) -> bool:
        self.checked.append(path)
        return self.existing

    def snapshot(self, root: Path) -> Snapshot:
        return self.snapshot_result

    def run(self, root: Path, argv: Sequence[str], timeout: float) -> CommandResult:
        self.runs.append((root, argv, timeout))
        return self.result


def _item(
    item_id: ItemId = "shout",
    position: int = 0,
    retired: bool = False,
    check: tuple[str, ...] | None = None,
) -> Item:
    return Item(
        id=item_id,
        topic="basics",
        title=item_id.title(),
        difficulty=None,
        position=position,
        external_id=None,
        retired=retired,
        statement=Path("content") / item_id / "statement.md",
        workspace=Path("content") / item_id / "workspace",
        check=check,
        evaluators=(),
        claims=(),
    )


def _curriculum(items: tuple[Item, ...] | None = None) -> Curriculum:
    return Curriculum(
        id=CURRICULUM,
        title="Example",
        version="0.1.0",
        source="local",
        license="CC0-1.0",
        root=Path("/curriculum"),
        manifest_hash="0" * 64,
        topics=(Topic(id="basics", title="Basics", summary="", prereqs=(), position=0),),
        items=items if items is not None else (_item(), _item("dedupe", 1)),
        evaluators=(),
        display=Display(topic="Module", item="Exercise", outline="Path"),
        server=None,
        capabilities={},
        contracts=(),
    )


def _session(
    *,
    session_id: SessionId = "session-1",
    item: ItemId = "shout",
    kind: AttemptKind = AttemptKind.SOLVE,
    workspace: Path = WORKSPACE,
    status: Status = Status.ACTIVE,
) -> Session:
    return Session(
        id=session_id,
        curriculum=CURRICULUM,
        item=item,
        kind=kind,
        phase=Phase.SOLVING,
        started_at=NOW,
        ended_at=None,
        status=status,
        workspace=workspace,
    )


def _card(item: ItemId = "shout", due_at: datetime = FUTURE) -> Card:
    return Card(
        curriculum=CURRICULUM,
        item=item,
        stability=2.4,
        difficulty=4.93,
        reps=1,
        lapses=0,
        due_at=due_at,
        last_review_at=due_at - timedelta(days=2),
        created_at=due_at - timedelta(days=2),
    )


def test_a_new_session_starts_with_the_next_item() -> None:
    repo = FakeRepo()
    workspace = FakeWorkspace()

    started = start_or_resume(repo, workspace, _curriculum(), NOW)

    assert started is not None
    assert started.created
    assert started.item.id == "shout"
    session = started.session
    assert uuid.UUID(session.id)
    assert session.curriculum == CURRICULUM
    assert session.item == "shout"
    assert session.kind is AttemptKind.SOLVE
    assert session.phase is Phase.SOLVING
    assert session.status is Status.ACTIVE
    assert session.started_at == NOW
    assert session.ended_at is None
    assert session.check_output is None
    assert session.workspace == WORKSPACE.parent / session.id
    [(curriculum_arg, item_arg, session_arg)] = workspace.created
    assert curriculum_arg.id == CURRICULUM
    assert item_arg is started.item
    assert session_arg == session.id
    assert repo.saved == [session]
    assert workspace.checked == []


def test_an_active_session_with_its_workspace_resumes_untouched() -> None:
    active = replace(_session(), check_output="1 failed")
    repo = FakeRepo(active=active)
    workspace = FakeWorkspace()
    curriculum = _curriculum()

    started = start_or_resume(repo, workspace, curriculum, NOW)

    assert started is not None
    assert not started.created
    assert started.session is active
    assert started.item.id == "shout"
    assert workspace.checked == [WORKSPACE]
    assert workspace.created == []
    assert repo.saved == []


def test_a_missing_workspace_abandons_the_session_and_starts_a_new_one() -> None:
    active = _session(session_id="stale")
    repo = FakeRepo(active=active)
    workspace = FakeWorkspace(existing=False)

    started = start_or_resume(repo, workspace, _curriculum(), NOW)

    assert started is not None
    assert started.created
    assert started.session.id != "stale"
    abandoned = replace(active, status=Status.ABANDONED, ended_at=NOW)
    assert repo.saved == [abandoned, started.session]
    assert workspace.checked == [WORKSPACE]


def test_an_active_session_for_a_retired_item_is_abandoned() -> None:
    active = _session()
    repo = FakeRepo(active=active)
    curriculum = _curriculum((_item(retired=True),))

    started = start_or_resume(repo, FakeWorkspace(), curriculum, NOW)

    assert started is None
    assert repo.saved == [replace(active, status=Status.ABANDONED, ended_at=NOW)]


def test_no_task_returns_none_without_starting_a_session() -> None:
    repo = FakeRepo(cards=[_card()])
    workspace = FakeWorkspace()
    curriculum = _curriculum((_item(),))

    started = start_or_resume(repo, workspace, curriculum, NOW)

    assert started is None
    assert repo.saved == []
    assert workspace.created == []


def test_record_check_stores_the_output_on_the_returned_session() -> None:
    repo = FakeRepo()
    workspace = FakeWorkspace(result=CommandResult(1, "1 failed\n", "", False))
    session = _session()
    item = _item(check=("python", "check.py"))

    checked, result = record_check(session, item, workspace, repo)

    assert result == workspace.result
    assert checked == replace(session, check_output="1 failed")
    assert session.check_output is None
    assert repo.saved == [checked]
    assert workspace.runs == [(WORKSPACE, ("python", "check.py"), 60.0)]


def test_record_check_names_a_timeout_in_the_stored_output() -> None:
    workspace = FakeWorkspace(result=CommandResult(-1, "", "", True))
    item = _item(check=("python", "check.py"))

    checked, _ = record_check(_session(), item, workspace, FakeRepo())

    assert checked.check_output == "check timed out"


def test_an_item_without_a_check_record_is_untouched() -> None:
    repo = FakeRepo()
    workspace = FakeWorkspace()
    session = _session()

    checked, result = record_check(session, _item(), workspace, repo)

    assert checked is session
    assert result is None
    assert workspace.runs == []
    assert repo.saved == []


def test_abandon_ends_the_session_without_an_attempt() -> None:
    session = _session()
    repo = FakeRepo()

    abandoned = abandon(session, repo, NOW)

    assert abandoned.status is Status.ABANDONED
    assert abandoned.ended_at == NOW
    assert abandoned.phase is Phase.SOLVING
    assert abandoned.check_output is None
    assert repo.saved == [abandoned]

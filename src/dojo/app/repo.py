"""The repository port: sessions, attempts, history, snapshots and discussion."""

from collections.abc import Sequence
from datetime import datetime
from typing import Protocol

from dojo.domain.ai import AiCall
from dojo.domain.catalog import Curriculum
from dojo.domain.history import AttemptDetail, DiscussionTurn, SnapshotRecord
from dojo.domain.ids import AttemptId, CurriculumId, SessionId, SessionMode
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


class Repo(Protocol):
    def save_curriculum(self, curriculum: Curriculum) -> None:
        """Upsert the catalog; mark rows absent from the manifest as not present."""
        ...

    def set_enrolled(self, curriculum_id: CurriculumId, enrolled: bool) -> None: ...

    def curricula(self) -> list[CurriculumRecord]: ...

    def curriculum(self, curriculum_id: CurriculumId) -> Curriculum | None: ...

    def cards(self, curriculum_id: CurriculumId) -> list[Card]: ...

    def save_card(self, card: Card) -> None: ...

    def history(self, limit: int | None) -> list[SessionRecord]: ...

    def attempt_count(self, session_id: SessionId) -> int: ...

    def attempt_detail_at(self, ordinal: int) -> AttemptDetail | None: ...

    def latest_attempt(self, session_id: SessionId) -> AttemptDetail | None: ...

    def save_snapshot(
        self,
        session_id: SessionId,
        mode: SessionMode,
        reason: str,
        files: Sequence[SubmissionFile],
        created_at: datetime,
    ) -> None: ...

    def snapshots(self, session_id: SessionId) -> list[SnapshotRecord]: ...

    def save_discussion_turn(self, session_id: SessionId, turn: DiscussionTurn) -> None: ...

    def discussion_turns(self, session_id: SessionId) -> list[DiscussionTurn]: ...

    def save_session(self, session: Session) -> None: ...

    def active_session(self, curriculum_id: CurriculumId) -> Session | None: ...

    def save_submission(
        self,
        session: Session,
        attempt: Attempt,
        files: Sequence[SubmissionFile],
        evidence: Sequence[Evidence],
        card: Card | None,
    ) -> None:
        """Record the completed session, attempt, files, evidence and card in one write."""
        ...

    def save_turn(self, session_id: SessionId, turn: Turn) -> None: ...

    def turns(self, session_id: SessionId) -> list[Turn]: ...

    def save_ai_call(self, call: AiCall) -> None: ...

    def save_review(self, attempt_id: AttemptId, review: Review) -> None: ...

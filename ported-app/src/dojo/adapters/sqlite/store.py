"""SQLite implementation of `dojo.app.ports.Repo`."""

import sqlite3
from collections.abc import Sequence
from datetime import UTC, datetime
from pathlib import Path

from dojo.adapters.sqlite import (
    ai_calls,
    cards,
    catalog,
    reviews,
    rows,
    sessions,
    snapshots,
    sql,
    submissions,
)
from dojo.adapters.sqlite import curriculum as catalog_reader
from dojo.adapters.sqlite.migrate import initialize
from dojo.domain.ai import AiCall
from dojo.domain.catalog import Curriculum
from dojo.domain.history import AttemptDetail, DiscussionTurn, SnapshotRecord
from dojo.domain.ids import AttemptId, AttemptKind, CurriculumId, Outcome, SessionId, SessionMode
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


def connect(path: Path | str) -> sqlite3.Connection:
    """Open a connection with the adapter's pragmas and a current schema."""
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("PRAGMA journal_mode = WAL")
    initialize(conn)
    return conn


class SqliteRepo:
    def __init__(self, conn: sqlite3.Connection) -> None:
        self._conn = conn

    def save_curriculum(self, curriculum: Curriculum) -> None:
        installed_at = rows.encode_time(datetime.now(UTC))
        with self._conn:
            catalog.mark_absent(self._conn, curriculum.id)
            catalog.save(self._conn, curriculum, installed_at)

    def set_enrolled(self, curriculum_id: CurriculumId, enrolled: bool) -> None:
        enrolled_at = rows.encode_time(datetime.now(UTC)) if enrolled else None
        with self._conn:
            self._conn.execute(sql.SET_ENROLLED, (enrolled_at, curriculum_id))

    def curricula(self) -> list[CurriculumRecord]:
        return [
            CurriculumRecord(
                id=row["curriculum_id"],
                title=row["title"],
                version=row["version"],
                source=row["source"],
                license=row["license"],
                root=Path(row["root"]),
                enrolled=row["enrolled_at"] is not None,
                item_count=row["item_count"],
                done_count=row["done_count"],
            )
            for row in self._conn.execute(sql.SELECT_CURRICULA)
        ]

    def curriculum(self, curriculum_id: CurriculumId) -> Curriculum | None:
        return catalog_reader.load(self._conn, curriculum_id)

    def cards(self, curriculum_id: CurriculumId) -> list[Card]:
        return [
            Card(
                curriculum=row["curriculum_id"],
                item=row["item_id"],
                stability=row["stability"],
                difficulty=row["difficulty"],
                reps=row["reps"],
                lapses=row["lapses"],
                due_at=rows.decode_time(row["due_at"]),
                last_review_at=rows.decode_optional_time(row["last_review_at"]),
                created_at=rows.decode_time(row["created_at"]),
            )
            for row in self._conn.execute(sql.SELECT_CARDS, (curriculum_id,))
        ]

    def save_card(self, card: Card) -> None:
        with self._conn:
            cards.save(self._conn, card)

    def history(self, limit: int | None) -> list[SessionRecord]:
        return [
            SessionRecord(
                id=row["session_id"],
                attempt_id=row["attempt_id"],
                curriculum=row["curriculum_id"],
                item=row["item_id"],
                item_title=row["item_title"],
                kind=rows.decode_enum(AttemptKind, row["kind"]),
                submitted_at=rows.decode_time(row["submitted_at"]),
                grade=rows.decode_grade(row["grade"]),
                outcome=rows.decode_optional_enum(Outcome, row["outcome"]),
            )
            for row in self._conn.execute(sql.SELECT_HISTORY, (-1 if limit is None else limit,))
        ]

    def save_session(self, session: Session) -> None:
        with self._conn:
            sessions.save(self._conn, session)

    def active_session(self, curriculum_id: CurriculumId) -> Session | None:
        return sessions.active(self._conn, curriculum_id)

    def save_submission(
        self,
        session: Session,
        attempt: Attempt,
        files: Sequence[SubmissionFile],
        evidence: Sequence[Evidence],
        card: Card | None,
    ) -> None:
        submissions.save(self._conn, session, attempt, files, evidence, card)

    def attempt_count(self, session_id: SessionId) -> int:
        return submissions.count_for(self._conn, session_id)

    def attempt_detail_at(self, ordinal: int) -> AttemptDetail | None:
        return submissions.detail_at(self._conn, ordinal)

    def latest_attempt(self, session_id: SessionId) -> AttemptDetail | None:
        return submissions.latest_detail(self._conn, session_id)

    def save_snapshot(
        self,
        session_id: SessionId,
        mode: SessionMode,
        reason: str,
        files: Sequence[SubmissionFile],
        created_at: datetime,
    ) -> None:
        with self._conn:
            snapshots.save(self._conn, session_id, mode, reason, tuple(files), created_at)

    def snapshots(self, session_id: SessionId) -> list[SnapshotRecord]:
        return snapshots.list_for(self._conn, session_id)

    def save_discussion_turn(self, session_id: SessionId, turn: DiscussionTurn) -> None:
        with self._conn:
            sessions.save_discussion_turn(self._conn, session_id, turn)

    def discussion_turns(self, session_id: SessionId) -> list[DiscussionTurn]:
        return sessions.discussion_turns(self._conn, session_id)

    def save_turn(self, session_id: SessionId, turn: Turn) -> None:
        with self._conn:
            sessions.save_turn(self._conn, session_id, turn)

    def turns(self, session_id: SessionId) -> list[Turn]:
        return sessions.turns(self._conn, session_id)

    def save_ai_call(self, call: AiCall) -> None:
        with self._conn:
            ai_calls.save(self._conn, call)

    def save_review(self, attempt_id: AttemptId, review: Review) -> None:
        with self._conn:
            reviews.save(self._conn, attempt_id, review)

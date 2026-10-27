"""SQLite implementation of `dojo.app.ports.Repo`."""

import sqlite3
from collections.abc import Sequence
from datetime import UTC, datetime
from pathlib import Path

from dojo.adapters.sqlite import catalog, rows, sql
from dojo.adapters.sqlite import curriculum as catalog_reader
from dojo.adapters.sqlite.migrate import initialize
from dojo.domain.catalog import Curriculum
from dojo.domain.ids import AttemptKind, CurriculumId, Outcome
from dojo.domain.learning import (
    Attempt,
    Card,
    CurriculumRecord,
    Evidence,
    Session,
    SessionRecord,
    SubmissionFile,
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
            self._conn.execute(
                sql.UPSERT_CARD,
                (
                    card.curriculum,
                    card.item,
                    card.stability,
                    card.difficulty,
                    card.reps,
                    card.lapses,
                    rows.encode_time(card.due_at),
                    rows.encode_optional_time(card.last_review_at),
                    rows.encode_time(card.created_at),
                ),
            )

    def history(self, limit: int) -> list[SessionRecord]:
        return [
            SessionRecord(
                id=row["session_id"],
                curriculum=row["curriculum_id"],
                item=row["item_id"],
                item_title=row["item_title"],
                kind=rows.decode_enum(AttemptKind, row["kind"]),
                submitted_at=rows.decode_time(row["submitted_at"]),
                grade=rows.decode_grade(row["grade"]),
                outcome=rows.decode_optional_enum(Outcome, row["outcome"]),
            )
            for row in self._conn.execute(sql.SELECT_HISTORY, (limit,))
        ]

    # Phase 2 (WP-A) implements these. They exist here so the `Repo` protocol is
    # satisfiable while the practice loop is being built.
    def save_session(self, session: Session) -> None:
        raise NotImplementedError("phase 2: session persistence")

    def active_session(self, curriculum_id: CurriculumId) -> Session | None:
        raise NotImplementedError("phase 2: session persistence")

    def save_submission(
        self,
        session: Session,
        attempt: Attempt,
        files: Sequence[SubmissionFile],
        evidence: Sequence[Evidence],
        card: Card | None,
    ) -> None:
        raise NotImplementedError("phase 2: submission persistence")

"""Persist a practice session and find the one a curriculum should resume."""

import sqlite3
from pathlib import Path

from dojo.adapters.sqlite import rows
from dojo.domain.ids import AttemptKind, CurriculumId, Phase, Status
from dojo.domain.learning import Session

UPSERT_SESSION = """
INSERT INTO sessions (
    session_id, curriculum_id, item_id, kind, phase, started_at, ended_at, status,
    workspace, check_output
) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
ON CONFLICT (session_id) DO UPDATE SET
    curriculum_id = excluded.curriculum_id, item_id = excluded.item_id,
    kind = excluded.kind, phase = excluded.phase, started_at = excluded.started_at,
    ended_at = excluded.ended_at, status = excluded.status,
    workspace = excluded.workspace, check_output = excluded.check_output
"""

SELECT_ACTIVE_SESSION = """
SELECT * FROM sessions
WHERE curriculum_id = ? AND status = 'active'
ORDER BY started_at DESC, session_id DESC
LIMIT 1
"""


def save(conn: sqlite3.Connection, session: Session) -> None:
    conn.execute(
        UPSERT_SESSION,
        (
            session.id,
            session.curriculum,
            session.item,
            session.kind.value,
            session.phase.value,
            rows.encode_time(session.started_at),
            rows.encode_optional_time(session.ended_at),
            session.status.value,
            None if session.workspace is None else str(session.workspace),
            session.check_output,
        ),
    )


def active(conn: sqlite3.Connection, curriculum_id: CurriculumId) -> Session | None:
    row = conn.execute(SELECT_ACTIVE_SESSION, (curriculum_id,)).fetchone()
    return None if row is None else _decode(row)


def _decode(row: sqlite3.Row) -> Session:
    workspace = row["workspace"]
    return Session(
        id=row["session_id"],
        curriculum=row["curriculum_id"],
        item=row["item_id"],
        kind=rows.decode_enum(AttemptKind, row["kind"]),
        phase=rows.decode_enum(Phase, row["phase"]),
        started_at=rows.decode_time(row["started_at"]),
        ended_at=rows.decode_optional_time(row["ended_at"]),
        status=rows.decode_enum(Status, row["status"]),
        workspace=None if workspace is None else Path(workspace),
        check_output=row["check_output"],
    )

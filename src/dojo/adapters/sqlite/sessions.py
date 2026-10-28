"""Persist a practice session, find the one to resume, and record its turns."""

import sqlite3
from pathlib import Path
from typing import Literal, cast

from dojo.adapters.sqlite import rows
from dojo.domain.history import DiscussionTurn
from dojo.domain.ids import AttemptKind, CurriculumId, Phase, SessionId, SessionMode, Status
from dojo.domain.learning import Session, Turn

UPSERT_SESSION = """
INSERT INTO sessions (
    session_id, curriculum_id, item_id, kind, phase, started_at, ended_at, status,
    workspace, check_output, hint_level, mode
) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
ON CONFLICT (session_id) DO UPDATE SET
    curriculum_id = excluded.curriculum_id, item_id = excluded.item_id,
    kind = excluded.kind, phase = excluded.phase, started_at = excluded.started_at,
    ended_at = excluded.ended_at, status = excluded.status,
    workspace = excluded.workspace, check_output = excluded.check_output,
    hint_level = excluded.hint_level, mode = excluded.mode
"""

SELECT_ACTIVE_SESSION = """
SELECT * FROM sessions
WHERE curriculum_id = ? AND status = 'active'
ORDER BY started_at DESC, session_id DESC
LIMIT 1
"""

INSERT_TURN = """
INSERT INTO session_turns (session_id, turn_id, role, content, created_at)
VALUES (
    ?,
    (SELECT COALESCE(MAX(turn_id), 0) + 1 FROM session_turns WHERE session_id = ?),
    ?, ?, ?
)
"""

SELECT_TURNS = """
SELECT role, content, created_at FROM session_turns
WHERE session_id = ?
ORDER BY turn_id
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
            session.hint_level,
            session.mode.value,
        ),
    )


def active(conn: sqlite3.Connection, curriculum_id: CurriculumId) -> Session | None:
    row = conn.execute(SELECT_ACTIVE_SESSION, (curriculum_id,)).fetchone()
    return None if row is None else _decode(row)


def get(conn: sqlite3.Connection, session_id: SessionId) -> Session | None:
    row = conn.execute("SELECT * FROM sessions WHERE session_id = ?", (session_id,)).fetchone()
    return None if row is None else _decode(row)


def save_turn(conn: sqlite3.Connection, session_id: SessionId, turn: Turn) -> None:
    conn.execute(
        INSERT_TURN,
        (
            session_id,
            session_id,
            turn.role,
            turn.content,
            rows.encode_time(turn.created_at),
        ),
    )


def turns(conn: sqlite3.Connection, session_id: SessionId) -> list[Turn]:
    return [_decode_turn(row) for row in conn.execute(SELECT_TURNS, (session_id,))]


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
        hint_level=row["hint_level"],
        mode=rows.decode_enum(SessionMode, row["mode"]),
    )


def _decode_turn(row: sqlite3.Row) -> Turn:
    role = cast(Literal["student", "tutor"], row["role"])
    return Turn(
        role=role,
        content=row["content"],
        created_at=rows.decode_time(row["created_at"]),
    )


INSERT_DISCUSSION_TURN = """
INSERT INTO session_discussion (session_id, turn_id, role, content, created_at)
VALUES (
    ?,
    (SELECT COALESCE(MAX(turn_id), 0) + 1 FROM session_discussion WHERE session_id = ?),
    ?, ?, ?
)
"""

SELECT_DISCUSSION_TURNS = """
SELECT role, content, created_at FROM session_discussion
WHERE session_id = ?
ORDER BY turn_id
"""


def save_discussion_turn(
    conn: sqlite3.Connection, session_id: SessionId, turn: DiscussionTurn
) -> None:
    conn.execute(
        INSERT_DISCUSSION_TURN,
        (session_id, session_id, turn.role, turn.content, rows.encode_time(turn.created_at)),
    )


def discussion_turns(conn: sqlite3.Connection, session_id: SessionId) -> list[DiscussionTurn]:
    return [
        _decode_discussion_turn(row) for row in conn.execute(SELECT_DISCUSSION_TURNS, (session_id,))
    ]


def _decode_discussion_turn(row: sqlite3.Row) -> DiscussionTurn:
    role = cast(Literal["student", "reviewer"], row["role"])
    return DiscussionTurn(
        role=role, content=row["content"], created_at=rows.decode_time(row["created_at"])
    )

"""Persist the solution snapshots taken at session stages and before questions."""

import sqlite3
from dataclasses import asdict
from datetime import datetime

from dojo.adapters.sqlite import rows
from dojo.domain.history import SnapshotRecord
from dojo.domain.ids import SessionId, SessionMode
from dojo.domain.learning import SubmissionFile

INSERT_SNAPSHOT = """
INSERT INTO session_snapshots (session_id, mode, reason, files_json, created_at)
VALUES (?, ?, ?, ?, ?)
"""

SELECT_SNAPSHOTS = """
SELECT mode, reason, files_json, created_at FROM session_snapshots
WHERE session_id = ?
ORDER BY snapshot_id
"""


def save(
    conn: sqlite3.Connection,
    session_id: SessionId,
    mode: SessionMode,
    reason: str,
    files: tuple[SubmissionFile, ...],
    created_at: datetime,
) -> None:
    conn.execute(
        INSERT_SNAPSHOT,
        (
            session_id,
            mode.value,
            reason,
            rows.encode_json([asdict(file) for file in files]),
            rows.encode_time(created_at),
        ),
    )


def list_for(conn: sqlite3.Connection, session_id: SessionId) -> list[SnapshotRecord]:
    return [
        SnapshotRecord(
            mode=rows.decode_enum(SessionMode, row["mode"]),
            reason=row["reason"],
            files=tuple(
                SubmissionFile(path=item["path"], content=item["content"])
                for item in rows.decode_json(row["files_json"])
            ),
            created_at=rows.decode_time(row["created_at"]),
        )
        for row in conn.execute(SELECT_SNAPSHOTS, (session_id,))
    ]

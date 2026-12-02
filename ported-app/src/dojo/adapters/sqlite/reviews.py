"""Write the reviewer's review of one attempt. An attempt has at most one review."""

import sqlite3

from dojo.adapters.sqlite import rows
from dojo.domain.ids import AttemptId
from dojo.domain.learning import Review

UPSERT_REVIEW = """
INSERT INTO reviews (attempt_id, agent, content, created_at)
VALUES (?, ?, ?, ?)
ON CONFLICT (attempt_id) DO UPDATE SET
    agent = excluded.agent, content = excluded.content, created_at = excluded.created_at
"""


def save(conn: sqlite3.Connection, attempt_id: AttemptId, review: Review) -> None:
    conn.execute(
        UPSERT_REVIEW,
        (
            attempt_id,
            review.agent,
            review.content,
            rows.encode_time(review.created_at),
        ),
    )

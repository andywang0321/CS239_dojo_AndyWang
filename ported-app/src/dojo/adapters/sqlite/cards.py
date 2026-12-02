"""Write one card. Cards are derived state and are never deleted."""

import sqlite3

from dojo.adapters.sqlite import rows, sql
from dojo.domain.learning import Card


def save(conn: sqlite3.Connection, card: Card) -> None:
    conn.execute(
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

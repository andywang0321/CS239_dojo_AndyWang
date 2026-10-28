"""Record model-call provenance. A call is never evidence and no schedule reads it."""

import sqlite3

from dojo.adapters.sqlite import rows
from dojo.domain.ai import AiCall

INSERT_AI_CALL = """
INSERT INTO ai_calls (
    session_id, purpose, provider, model, prompt_sha256, latency_ms, prompt_tokens,
    completion_tokens, created_at
) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
"""


def save(conn: sqlite3.Connection, call: AiCall) -> None:
    conn.execute(
        INSERT_AI_CALL,
        (
            call.session_id,
            call.purpose,
            call.provider,
            call.model,
            call.prompt_sha256,
            call.latency_ms,
            call.prompt_tokens,
            call.completion_tokens,
            rows.encode_time(call.created_at),
        ),
    )

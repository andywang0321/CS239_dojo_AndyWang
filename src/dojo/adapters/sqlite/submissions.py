"""Write one submission: completed session, attempt, files, evidence and card.

Every write happens in one transaction, so a failure leaves no half-recorded attempt:
the session keeps its previous state and no evidence or card appears.
"""

import hashlib
import sqlite3
from collections.abc import Sequence

from dojo.adapters.sqlite import cards, rows, sessions
from dojo.domain.learning import Attempt, Card, Evidence, Session, SubmissionFile

INSERT_ATTEMPT = """
INSERT INTO attempts (
    attempt_id, session_id, curriculum_id, item_id, kind, revision, submitted_at,
    duration_seconds, hint_count, grade, outcome, claims_json
) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
"""

INSERT_ATTEMPT_FILE = """
INSERT INTO attempt_files (attempt_id, revision, path, content, sha256)
VALUES (?, ?, ?, ?, ?)
"""

INSERT_EVIDENCE = """
INSERT INTO evidence (
    evidence_id, attempt_id, evaluator_id, assurance, outcome, score, summary,
    details_json, produced_at
) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
"""


def save(
    conn: sqlite3.Connection,
    session: Session,
    attempt: Attempt,
    files: Sequence[SubmissionFile],
    evidence: Sequence[Evidence],
    card: Card | None,
) -> None:
    with conn:
        sessions.save(conn, session)
        conn.execute(
            INSERT_ATTEMPT,
            (
                attempt.id,
                attempt.session,
                attempt.curriculum,
                attempt.item,
                attempt.kind.value,
                attempt.revision,
                rows.encode_time(attempt.submitted_at),
                attempt.duration_seconds,
                attempt.hint_count,
                attempt.grade,
                None if attempt.outcome is None else attempt.outcome.value,
                rows.encode_json(dict(attempt.claims)),
            ),
        )
        for file in files:
            conn.execute(
                INSERT_ATTEMPT_FILE,
                (
                    attempt.id,
                    attempt.revision,
                    file.path,
                    file.content,
                    hashlib.sha256(file.content.encode("utf-8")).hexdigest(),
                ),
            )
        for item in evidence:
            conn.execute(
                INSERT_EVIDENCE,
                (
                    f"{attempt.id}:{item.evaluator}",
                    attempt.id,
                    item.evaluator,
                    item.assurance.value,
                    item.outcome.value,
                    item.score,
                    item.summary,
                    rows.encode_json(item.details),
                    rows.encode_time(item.produced_at),
                ),
            )
        if card is not None:
            cards.save(conn, card)

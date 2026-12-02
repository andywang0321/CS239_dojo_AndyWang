"""Write one submission: completed session, attempt, files, evidence and card.

Every write happens in one transaction, so a failure leaves no half-recorded attempt:
the session keeps its previous state and no evidence or card appears.
"""

import hashlib
import sqlite3
from collections.abc import Sequence

from dojo.adapters.sqlite import cards, rows, sessions
from dojo.domain.history import AttemptDetail
from dojo.domain.ids import Assurance, AttemptId, AttemptKind, Outcome, SessionId
from dojo.domain.learning import Attempt, Card, Evidence, Review, Session, SubmissionFile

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


SELECT_ATTEMPT = "SELECT * FROM attempts WHERE attempt_id = ?"
SELECT_ATTEMPT_AT = """
SELECT attempt_id FROM attempts
ORDER BY submitted_at DESC, attempt_id DESC
LIMIT 1 OFFSET ?
"""
SELECT_ATTEMPT_FILES = """
SELECT path, content FROM attempt_files
WHERE attempt_id = ?
ORDER BY path
"""
SELECT_ATTEMPT_EVIDENCE = """
SELECT evaluator_id, assurance, outcome, score, summary, details_json, produced_at
FROM evidence WHERE attempt_id = ? ORDER BY evidence_id
"""
SELECT_ATTEMPT_REVIEW = "SELECT agent, content, created_at FROM reviews WHERE attempt_id = ?"


def count_for(conn: sqlite3.Connection, session_id: SessionId) -> int:
    row = conn.execute(
        "SELECT COUNT(*) FROM attempts WHERE session_id = ?", (session_id,)
    ).fetchone()
    assert row is not None
    return int(row[0])


def detail_at(conn: sqlite3.Connection, ordinal: int) -> AttemptDetail | None:
    if ordinal < 1:
        return None
    row = conn.execute(SELECT_ATTEMPT_AT, (ordinal - 1,)).fetchone()
    return None if row is None else detail(conn, row["attempt_id"])


def latest_detail(conn: sqlite3.Connection, session_id: SessionId) -> AttemptDetail | None:
    row = conn.execute(
        "SELECT attempt_id FROM attempts WHERE session_id = ? "
        "ORDER BY submitted_at DESC, attempt_id DESC LIMIT 1",
        (session_id,),
    ).fetchone()
    return None if row is None else detail(conn, row["attempt_id"])


def detail(conn: sqlite3.Connection, attempt_id: AttemptId) -> AttemptDetail | None:
    row = conn.execute(SELECT_ATTEMPT, (attempt_id,)).fetchone()
    if row is None:
        return None
    session = sessions.get(conn, row["session_id"])
    if session is None:
        return None
    return AttemptDetail(
        session=session,
        attempt=_attempt(row),
        files=tuple(
            SubmissionFile(path=item["path"], content=item["content"])
            for item in conn.execute(SELECT_ATTEMPT_FILES, (attempt_id,))
        ),
        evidence=tuple(
            _evidence(item) for item in conn.execute(SELECT_ATTEMPT_EVIDENCE, (attempt_id,))
        ),
        review=_review(conn, attempt_id),
    )


def _attempt(row: sqlite3.Row) -> Attempt:
    return Attempt(
        id=row["attempt_id"],
        session=row["session_id"],
        curriculum=row["curriculum_id"],
        item=row["item_id"],
        kind=AttemptKind(row["kind"]),
        revision=row["revision"],
        submitted_at=rows.decode_time(row["submitted_at"]),
        duration_seconds=row["duration_seconds"],
        hint_count=row["hint_count"],
        grade=rows.decode_grade(row["grade"]),
        outcome=rows.decode_optional_enum(Outcome, row["outcome"]),
        claims=dict(rows.decode_json(row["claims_json"])),
    )


def _evidence(row: sqlite3.Row) -> Evidence:
    return Evidence(
        evaluator=row["evaluator_id"],
        assurance=Assurance(row["assurance"]),
        outcome=Outcome(row["outcome"]),
        score=row["score"],
        summary=row["summary"],
        details=rows.decode_json(row["details_json"]),
        produced_at=rows.decode_time(row["produced_at"]),
    )


def _review(conn: sqlite3.Connection, attempt_id: AttemptId) -> Review | None:
    row = conn.execute(SELECT_ATTEMPT_REVIEW, (attempt_id,)).fetchone()
    if row is None:
        return None
    return Review(
        agent=row["agent"],
        content=row["content"],
        created_at=rows.decode_time(row["created_at"]),
    )

"""Bring a database up to the current schema version.

Version 1 is the phase-1 schema; version 2 adds the session's workspace and check
output; version 3 adds the hint level, the turn transcript and model-call provenance;
version 4 adds the curriculum's A2A agent declarations; version 5 adds the curriculum's
post-solve reflection questions; version 6 adds the mode, discussion transcript and
solution snapshots. Additive migrations are `version -> statements` steps
here; `initialize` is idempotent at the current version and refuses a database written by
a newer dojo.
"""

import sqlite3

from dojo.adapters.sqlite.schema import DDL, SCHEMA_VERSION

#: Steps that take a database from `version` to `version + 1`.
MIGRATIONS: dict[int, tuple[str, ...]] = {
    1: (
        "ALTER TABLE sessions ADD COLUMN workspace TEXT",
        "ALTER TABLE sessions ADD COLUMN check_output TEXT",
    ),
    2: (
        "ALTER TABLE sessions ADD COLUMN hint_level INTEGER NOT NULL DEFAULT 0",
        """
        CREATE TABLE session_turns (
            session_id TEXT NOT NULL REFERENCES sessions (session_id) ON DELETE CASCADE,
            turn_id INTEGER NOT NULL,
            role TEXT NOT NULL CHECK (role IN ('student', 'tutor')),
            content TEXT NOT NULL,
            created_at TEXT NOT NULL,
            PRIMARY KEY (session_id, turn_id)
        )
        """,
        """
        CREATE TABLE ai_calls (
            call_id INTEGER PRIMARY KEY AUTOINCREMENT,
            session_id TEXT,
            purpose TEXT NOT NULL CHECK (purpose IN ('tutor', 'teacher', 'reviewer', 'auditor')),
            provider TEXT NOT NULL, model TEXT NOT NULL, prompt_sha256 TEXT NOT NULL,
            latency_ms INTEGER NOT NULL, prompt_tokens INTEGER, completion_tokens INTEGER,
            created_at TEXT NOT NULL
        )
        """,
    ),
    3: ("ALTER TABLE curricula ADD COLUMN agents_json TEXT NOT NULL DEFAULT '{}'",),
    4: ("ALTER TABLE curricula ADD COLUMN reflection_json TEXT NOT NULL DEFAULT '[]'",),
    5: (
        "ALTER TABLE sessions ADD COLUMN mode TEXT NOT NULL DEFAULT 'solve'",
        """
        CREATE TABLE session_discussion (
            session_id TEXT NOT NULL REFERENCES sessions (session_id) ON DELETE CASCADE,
            turn_id INTEGER NOT NULL,
            role TEXT NOT NULL CHECK (role IN ('student', 'reviewer')),
            content TEXT NOT NULL,
            created_at TEXT NOT NULL,
            PRIMARY KEY (session_id, turn_id)
        )
        """,
        """
        CREATE TABLE session_snapshots (
            snapshot_id INTEGER PRIMARY KEY AUTOINCREMENT,
            session_id TEXT NOT NULL REFERENCES sessions (session_id) ON DELETE CASCADE,
            mode TEXT NOT NULL CHECK (mode IN ('solve', 'discussion', 'polish')),
            reason TEXT NOT NULL,
            files_json TEXT NOT NULL,
            created_at TEXT NOT NULL
        )
        """,
    ),
}


class SchemaVersionError(RuntimeError):
    """The database schema is newer than this code understands."""


def initialize(conn: sqlite3.Connection) -> None:
    version = _version(conn)
    if version > SCHEMA_VERSION:
        raise SchemaVersionError(
            f"database schema is version {version}; this dojo understands {SCHEMA_VERSION}"
        )
    if version == SCHEMA_VERSION:
        return
    with conn:
        if version == 0:
            _create(conn)
        else:
            _upgrade(conn, version)
        conn.execute(f"PRAGMA user_version = {SCHEMA_VERSION}")


def _version(conn: sqlite3.Connection) -> int:
    row = conn.execute("PRAGMA user_version").fetchone()
    assert row is not None
    return int(row[0])


def _create(conn: sqlite3.Connection) -> None:
    for statement in DDL:
        conn.execute(statement)


def _upgrade(conn: sqlite3.Connection, version: int) -> None:
    for step in range(version, SCHEMA_VERSION):
        for statement in MIGRATIONS[step]:
            conn.execute(statement)

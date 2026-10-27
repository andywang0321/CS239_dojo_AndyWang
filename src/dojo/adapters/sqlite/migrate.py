"""Bring a database up to the current schema version.

Version 1 is the fresh phase-1 schema. Future additive migrations are added as
`version -> statements` steps here; `initialize` is idempotent and refuses a database
written by a newer dojo.
"""

import sqlite3

from dojo.adapters.sqlite.schema import DDL, SCHEMA_VERSION


class SchemaVersionError(RuntimeError):
    """The database schema is newer than this code understands."""


def initialize(conn: sqlite3.Connection) -> None:
    row = conn.execute("PRAGMA user_version").fetchone()
    assert row is not None
    version = int(row[0])
    if version > SCHEMA_VERSION:
        raise SchemaVersionError(
            f"database schema is version {version}; this dojo understands {SCHEMA_VERSION}"
        )
    if version == SCHEMA_VERSION:
        return
    with conn:
        for statement in DDL:
            conn.execute(statement)
        conn.execute(f"PRAGMA user_version = {SCHEMA_VERSION}")

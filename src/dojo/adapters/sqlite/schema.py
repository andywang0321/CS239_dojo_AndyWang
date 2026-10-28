"""The current schema: one learner, one database, no users table.

`curricula` stores the fields that do not normalize — display words, the server spec,
capabilities, contracts and aliases — as JSON text. `installed_at` is set once;
`enrolled_at IS NULL` means installed but not enrolled. Catalog rows are never deleted
on re-enrollment: `present` says whether the latest manifest still declares the row, and
`position` keeps declaration order, so cards and history stay addressable.

Version 2 adds the session's workspace path and the output of its last `check`. Version 3
adds the session's hint level, its tutor transcript and the provenance of model calls.
Version 4 adds the curriculum's A2A agent declarations. Version 5 adds the curriculum's
post-solve reflection questions. Version 6 adds the session mode, the discussion
transcript and the solution snapshots.
"""

SCHEMA_VERSION = 6

DDL: tuple[str, ...] = (
    """
    CREATE TABLE curricula (
        curriculum_id TEXT PRIMARY KEY,
        title TEXT NOT NULL, version TEXT NOT NULL, source TEXT NOT NULL,
        license TEXT NOT NULL, root TEXT NOT NULL, manifest_hash TEXT NOT NULL,
        installed_at TEXT NOT NULL, enrolled_at TEXT,
        display_json TEXT NOT NULL, server_json TEXT, capabilities_json TEXT NOT NULL,
        agents_json TEXT NOT NULL DEFAULT '{}',
        reflection_json TEXT NOT NULL DEFAULT '[]',
        contracts_json TEXT NOT NULL, aliases_json TEXT NOT NULL
    )
    """,
    """
    CREATE TABLE topics (
        curriculum_id TEXT NOT NULL, topic_id TEXT NOT NULL,
        title TEXT NOT NULL, summary TEXT NOT NULL, prereqs_json TEXT NOT NULL,
        position INTEGER NOT NULL, present INTEGER NOT NULL CHECK (present IN (0, 1)),
        PRIMARY KEY (curriculum_id, topic_id),
        FOREIGN KEY (curriculum_id) REFERENCES curricula (curriculum_id) ON DELETE CASCADE
    )
    """,
    """
    CREATE TABLE items (
        curriculum_id TEXT NOT NULL, item_id TEXT NOT NULL, topic_id TEXT NOT NULL,
        title TEXT NOT NULL, difficulty TEXT, external_id TEXT,
        position INTEGER NOT NULL, retired INTEGER NOT NULL CHECK (retired IN (0, 1)),
        present INTEGER NOT NULL CHECK (present IN (0, 1)),
        statement TEXT NOT NULL, workspace TEXT NOT NULL, check_json TEXT,
        evaluators_json TEXT NOT NULL, claims_json TEXT NOT NULL,
        PRIMARY KEY (curriculum_id, item_id),
        FOREIGN KEY (curriculum_id, topic_id) REFERENCES topics (curriculum_id, topic_id),
        FOREIGN KEY (curriculum_id) REFERENCES curricula (curriculum_id) ON DELETE CASCADE
    )
    """,
    """
    CREATE UNIQUE INDEX items_external_id
        ON items (curriculum_id, external_id) WHERE external_id IS NOT NULL
    """,
    """
    CREATE TABLE evaluators (
        curriculum_id TEXT NOT NULL, evaluator_id TEXT NOT NULL, tool TEXT NOT NULL,
        assurance TEXT NOT NULL CHECK (assurance IN ('machine', 'measured', 'judged', 'self')),
        required INTEGER NOT NULL CHECK (required IN (0, 1)),
        timeout_seconds REAL NOT NULL, position INTEGER NOT NULL,
        present INTEGER NOT NULL CHECK (present IN (0, 1)),
        PRIMARY KEY (curriculum_id, evaluator_id),
        FOREIGN KEY (curriculum_id) REFERENCES curricula (curriculum_id) ON DELETE CASCADE
    )
    """,
    """
    CREATE TABLE cards (
        curriculum_id TEXT NOT NULL, item_id TEXT NOT NULL,
        stability REAL NOT NULL, difficulty REAL NOT NULL, reps INTEGER NOT NULL,
        lapses INTEGER NOT NULL, due_at TEXT NOT NULL, last_review_at TEXT,
        created_at TEXT NOT NULL,
        PRIMARY KEY (curriculum_id, item_id),
        FOREIGN KEY (curriculum_id, item_id)
            REFERENCES items (curriculum_id, item_id) ON DELETE RESTRICT
    )
    """,
    """
    CREATE TABLE sessions (
        session_id TEXT PRIMARY KEY, curriculum_id TEXT NOT NULL, item_id TEXT,
        kind TEXT NOT NULL CHECK (kind IN ('solve', 'warmup', 'learn')),
        phase TEXT NOT NULL CHECK (phase IN ('solving', 'post_solve', 'learning')),
        started_at TEXT NOT NULL, ended_at TEXT,
        status TEXT NOT NULL CHECK (status IN ('active', 'completed', 'abandoned')),
        workspace TEXT, check_output TEXT,
        hint_level INTEGER NOT NULL DEFAULT 0,
        mode TEXT NOT NULL DEFAULT 'solve' CHECK (mode IN ('solve', 'discussion', 'polish')),
        FOREIGN KEY (curriculum_id) REFERENCES curricula (curriculum_id),
        FOREIGN KEY (curriculum_id, item_id) REFERENCES items (curriculum_id, item_id)
    )
    """,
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
    """
    CREATE TABLE attempts (
        attempt_id TEXT PRIMARY KEY,
        session_id TEXT NOT NULL REFERENCES sessions (session_id) ON DELETE CASCADE,
        curriculum_id TEXT NOT NULL, item_id TEXT NOT NULL,
        kind TEXT NOT NULL CHECK (kind IN ('solve', 'warmup', 'learn')),
        revision INTEGER NOT NULL, submitted_at TEXT NOT NULL,
        duration_seconds REAL, hint_count INTEGER NOT NULL,
        grade INTEGER CHECK (grade BETWEEN 1 AND 4),
        outcome TEXT CHECK (outcome IN ('pass', 'fail', 'partial', 'error', 'unresolved')),
        claims_json TEXT NOT NULL,
        FOREIGN KEY (curriculum_id, item_id) REFERENCES items (curriculum_id, item_id)
    )
    """,
    """
    CREATE TABLE attempt_files (
        attempt_id TEXT NOT NULL REFERENCES attempts (attempt_id) ON DELETE CASCADE,
        revision INTEGER NOT NULL, path TEXT NOT NULL, content TEXT NOT NULL,
        sha256 TEXT NOT NULL,
        PRIMARY KEY (attempt_id, revision, path)
    )
    """,
    """
    CREATE TABLE evidence (
        evidence_id TEXT PRIMARY KEY,
        attempt_id TEXT NOT NULL REFERENCES attempts (attempt_id) ON DELETE CASCADE,
        evaluator_id TEXT NOT NULL,
        assurance TEXT NOT NULL CHECK (assurance IN ('machine', 'measured', 'judged', 'self')),
        outcome TEXT NOT NULL CHECK (outcome IN ('pass', 'fail', 'partial', 'error', 'unresolved')),
        score REAL, summary TEXT NOT NULL, details_json TEXT NOT NULL,
        produced_at TEXT NOT NULL
    )
    """,
    """
    CREATE TABLE reviews (
        attempt_id TEXT PRIMARY KEY REFERENCES attempts (attempt_id) ON DELETE CASCADE,
        agent TEXT NOT NULL, content TEXT NOT NULL, created_at TEXT NOT NULL
    )
    """,
)

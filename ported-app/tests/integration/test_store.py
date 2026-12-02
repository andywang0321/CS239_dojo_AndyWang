import hashlib
import sqlite3
from collections.abc import Iterator
from contextlib import closing
from dataclasses import replace
from datetime import UTC, datetime, timedelta, timezone
from pathlib import Path
from typing import Literal

import pytest

from dojo.adapters.sqlite import SchemaVersionError, SqliteRepo, connect, initialize
from dojo.adapters.sqlite.schema import SCHEMA_VERSION
from dojo.app.ports import Repo
from dojo.domain.ai import AiCall, Purpose
from dojo.domain.catalog import (
    Agent,
    Aliases,
    Capability,
    Curriculum,
    Display,
    Evaluator,
    Item,
    ServerSpec,
    Topic,
)
from dojo.domain.ids import Assurance, AttemptKind, Grade, Outcome, Phase, Status
from dojo.domain.learning import (
    Attempt,
    Card,
    Evidence,
    Review,
    Session,
    SessionRecord,
    SubmissionFile,
    Turn,
)

TABLES = {
    "ai_calls",
    "attempt_files",
    "attempts",
    "cards",
    "curricula",
    "evaluators",
    "evidence",
    "items",
    "reviews",
    "session_turns",
    "sessions",
    "topics",
}

STARTED_AT = datetime(2026, 10, 27, 9, 0, tzinfo=UTC)
SUBMITTED_AT = datetime(2026, 10, 27, 9, 30, tzinfo=UTC)

V1_SESSIONS_DDL = """
CREATE TABLE sessions (
    session_id TEXT PRIMARY KEY, curriculum_id TEXT NOT NULL, item_id TEXT,
    kind TEXT NOT NULL CHECK (kind IN ('solve', 'warmup', 'learn')),
    phase TEXT NOT NULL CHECK (phase IN ('solving', 'post_solve', 'learning')),
    started_at TEXT NOT NULL, ended_at TEXT,
    status TEXT NOT NULL CHECK (status IN ('active', 'completed', 'abandoned'))
)
"""

V2_SCHEMA_DDL = (
    """
    CREATE TABLE sessions (
        session_id TEXT PRIMARY KEY, curriculum_id TEXT NOT NULL, item_id TEXT,
        kind TEXT NOT NULL CHECK (kind IN ('solve', 'warmup', 'learn')),
        phase TEXT NOT NULL CHECK (phase IN ('solving', 'post_solve', 'learning')),
        started_at TEXT NOT NULL, ended_at TEXT,
        status TEXT NOT NULL CHECK (status IN ('active', 'completed', 'abandoned')),
        workspace TEXT, check_output TEXT
    )
    """,
    """
    CREATE TABLE attempts (
        attempt_id TEXT PRIMARY KEY, session_id TEXT NOT NULL,
        curriculum_id TEXT NOT NULL, item_id TEXT NOT NULL,
        kind TEXT NOT NULL, revision INTEGER NOT NULL, submitted_at TEXT NOT NULL,
        duration_seconds REAL, hint_count INTEGER NOT NULL,
        grade INTEGER, outcome TEXT, claims_json TEXT NOT NULL
    )
    """,
    """
    CREATE TABLE cards (
        curriculum_id TEXT NOT NULL, item_id TEXT NOT NULL,
        stability REAL NOT NULL, difficulty REAL NOT NULL, reps INTEGER NOT NULL,
        lapses INTEGER NOT NULL, due_at TEXT NOT NULL, last_review_at TEXT,
        created_at TEXT NOT NULL,
        PRIMARY KEY (curriculum_id, item_id)
    )
    """,
)


V3_CURRICULA_DDL = """
CREATE TABLE curricula (
    curriculum_id TEXT PRIMARY KEY,
    title TEXT NOT NULL, version TEXT NOT NULL, source TEXT NOT NULL,
    license TEXT NOT NULL, root TEXT NOT NULL, manifest_hash TEXT NOT NULL,
    installed_at TEXT NOT NULL, enrolled_at TEXT,
    display_json TEXT NOT NULL, server_json TEXT, capabilities_json TEXT NOT NULL,
    contracts_json TEXT NOT NULL, aliases_json TEXT NOT NULL
)
"""


def build_curriculum(root: Path, *, full: bool = True) -> Curriculum:
    topics = (
        Topic(id="basics", title="Basics", summary="Warm up.", prereqs=(), position=0),
        Topic(
            id="collections",
            title="Collections",
            summary="Keep the first occurrence.",
            prereqs=("basics",),
            position=1,
        ),
    )
    items = [
        Item(
            id="shout",
            topic="basics",
            title="Shout",
            difficulty="intro",
            position=0,
            external_id="ext-shout",
            retired=False,
            statement=root / "content" / "shout" / "statement.md",
            workspace=root / "content" / "shout" / "workspace",
            check=("python", "check.py"),
            evaluators=("visible", "style"),
            claims=("correct", "efficient"),
        ),
        Item(
            id="sum_evens",
            topic="basics",
            title="Sum the evens",
            difficulty=None,
            position=1,
            external_id=None,
            retired=False,
            statement=root / "content" / "sum_evens" / "statement.md",
            workspace=root / "content" / "sum_evens" / "workspace",
            check=None,
            evaluators=(),
            claims=(),
        ),
    ]
    evaluators = (
        Evaluator(
            id="visible",
            tool="assess.visible",
            assurance=Assurance.MACHINE,
            required=True,
            timeout_seconds=30.0,
        ),
        Evaluator(
            id="style",
            tool="assess.style",
            assurance=Assurance.JUDGED,
            required=False,
            timeout_seconds=10.5,
        ),
    )
    if full:
        items.append(
            Item(
                id="dedupe",
                topic="collections",
                title="Dedupe",
                difficulty="core",
                position=2,
                external_id="ext-dedupe",
                retired=False,
                statement=root / "content" / "dedupe" / "statement.md",
                workspace=root / "content" / "dedupe" / "workspace",
                check=("python", "check.py"),
                evaluators=("visible",),
                claims=(),
            )
        )
    else:
        evaluators = evaluators[:1]
    return Curriculum(
        id="example",
        title="dojo example",
        version="0.1.0",
        source="https://example.invalid/dojo-example",
        license="CC0-1.0",
        root=root,
        manifest_hash="sha256:0123456789abcdef",
        topics=topics,
        items=tuple(items),
        evaluators=evaluators,
        display=Display(
            topic="Module",
            item="Exercise",
            outline="Path",
            difficulty=("intro", "core"),
        ),
        server=ServerSpec(command=("python", "-m", "example.server"), transport="stdio"),
        capabilities={
            "assess": Capability(impl="mcp", tool="assess.visible"),
            "assist": Capability(
                impl="llm",
                prompt="Give one hint.",
                model="deepseek-chat",
                hint_policy="one line",
            ),
        },
        contracts=("attempt-v1", "evidence-v1"),
        aliases=Aliases(topics={"bsics": "basics"}, items={"shout_item": "shout"}),
    )


def build_card(item: str = "shout", *, due_at: datetime | None = None) -> Card:
    return Card(
        curriculum="example",
        item=item,
        stability=2.5,
        difficulty=4.0,
        reps=3,
        lapses=1,
        due_at=due_at or datetime(2026, 10, 30, 9, 0, tzinfo=UTC),
        last_review_at=datetime(2026, 10, 27, 9, 0, tzinfo=UTC),
        created_at=datetime(2026, 10, 20, 9, 0, tzinfo=UTC),
    )


def build_session(
    session_id: str = "session-1",
    *,
    item: str | None = "shout",
    status: Status = Status.ACTIVE,
    kind: AttemptKind = AttemptKind.SOLVE,
    phase: Phase = Phase.SOLVING,
    started_at: datetime = STARTED_AT,
    ended_at: datetime | None = None,
    workspace: Path | None = None,
    check_output: str | None = None,
    hint_level: int = 0,
) -> Session:
    return Session(
        id=session_id,
        curriculum="example",
        item=item,
        kind=kind,
        phase=phase,
        started_at=started_at,
        ended_at=ended_at,
        status=status,
        workspace=workspace,
        check_output=check_output,
        hint_level=hint_level,
    )


def build_turn(
    role: Literal["student", "tutor"] = "student",
    content: str = "How do I start?",
    created_at: datetime = STARTED_AT,
) -> Turn:
    return Turn(role=role, content=content, created_at=created_at)


def build_ai_call(
    *,
    purpose: Purpose = "tutor",
    session_id: str | None = "session-1",
    prompt_tokens: int | None = 120,
    completion_tokens: int | None = 40,
    created_at: datetime = SUBMITTED_AT,
) -> AiCall:
    return AiCall(
        purpose=purpose,
        provider="deepseek",
        model="deepseek-chat",
        prompt_sha256="a" * 64,
        latency_ms=850,
        prompt_tokens=prompt_tokens,
        completion_tokens=completion_tokens,
        created_at=created_at,
        session_id=session_id,
    )


def build_attempt(
    attempt_id: str = "attempt-1",
    *,
    session_id: str = "session-1",
    grade: Grade | None = 3,
    outcome: Outcome | None = Outcome.PASS,
) -> Attempt:
    return Attempt(
        id=attempt_id,
        session=session_id,
        curriculum="example",
        item="shout",
        kind=AttemptKind.SOLVE,
        revision=1,
        submitted_at=SUBMITTED_AT,
        duration_seconds=1800.0,
        hint_count=0,
        grade=grade,
        outcome=outcome,
        claims={"approach": "iterative"},
    )


def build_evidence(
    evaluator: str = "visible",
    *,
    outcome: Outcome = Outcome.PASS,
    assurance: Assurance = Assurance.MACHINE,
    score: float | None = 1.0,
    summary: str = "5/5 cases",
) -> Evidence:
    return Evidence(
        evaluator=evaluator,
        assurance=assurance,
        outcome=outcome,
        score=score,
        summary=summary,
        details={"passed": 5, "total": 5},
        produced_at=SUBMITTED_AT,
    )


def seed_curriculum(repo: Repo, tmp_path: Path) -> None:
    repo.save_curriculum(build_curriculum(tmp_path / "curricula" / "example"))


@pytest.fixture
def connection(tmp_path: Path) -> Iterator[sqlite3.Connection]:
    conn = connect(tmp_path / "dojo.db")
    try:
        yield conn
    finally:
        conn.close()


@pytest.fixture
def repo(connection: sqlite3.Connection) -> Repo:
    return SqliteRepo(connection)


def test_initialize_is_idempotent(tmp_path: Path) -> None:
    with closing(sqlite3.connect(tmp_path / "dojo.db")) as conn:
        initialize(conn)
        initialize(conn)
        version = conn.execute("PRAGMA user_version").fetchone()[0]
        tables = {
            row[0] for row in conn.execute("SELECT name FROM sqlite_master WHERE type = 'table'")
        }
    assert version == SCHEMA_VERSION
    assert tables >= TABLES


def test_initialize_refuses_a_newer_schema(tmp_path: Path) -> None:
    with closing(sqlite3.connect(tmp_path / "dojo.db")) as conn:
        conn.execute(f"PRAGMA user_version = {SCHEMA_VERSION + 1}")
        with pytest.raises(SchemaVersionError):
            initialize(conn)


def test_curriculum_round_trips(repo: Repo, tmp_path: Path) -> None:
    original = build_curriculum(tmp_path / "curricula" / "example")
    repo.save_curriculum(original)
    assert repo.curriculum("example") == original
    assert repo.curriculum("missing") is None


def test_curriculum_agent_declarations_round_trip(repo: Repo, tmp_path: Path) -> None:
    original = build_curriculum(tmp_path / "curricula" / "example")
    with_agents = replace(
        original,
        agents={"reviewer": Agent(id="reviewer", url="http://127.0.0.1:8765/")},
    )

    repo.save_curriculum(with_agents)

    loaded = repo.curriculum("example")
    assert loaded is not None
    assert loaded == with_agents
    assert loaded.agents == {"reviewer": Agent(id="reviewer", url="http://127.0.0.1:8765/")}


def test_a_curriculum_without_agents_loads_an_empty_mapping(repo: Repo, tmp_path: Path) -> None:
    repo.save_curriculum(build_curriculum(tmp_path / "curricula" / "example"))

    loaded = repo.curriculum("example")

    assert loaded is not None
    assert dict(loaded.agents) == {}


def test_items_are_ordered_by_topic_then_position(repo: Repo, tmp_path: Path) -> None:
    original = build_curriculum(tmp_path / "curricula" / "example")
    shout, sum_evens, dedupe = original.items
    interleaved = replace(
        original,
        items=(
            shout,  # basics, position 0
            replace(dedupe, position=0),  # collections, position 0
            sum_evens,  # basics, position 1
        ),
    )
    repo.save_curriculum(interleaved)

    loaded = repo.curriculum("example")

    assert loaded is not None
    assert [item.id for item in loaded.items] == ["shout", "sum_evens", "dedupe"]


def test_resaving_keeps_absent_rows_and_their_cards(
    repo: Repo, connection: sqlite3.Connection, tmp_path: Path
) -> None:
    root = tmp_path / "curricula" / "example"
    repo.save_curriculum(build_curriculum(root))
    installed_at = connection.execute("SELECT installed_at FROM curricula").fetchone()[0]
    repo.save_card(build_card("dedupe"))

    repo.save_curriculum(build_curriculum(root, full=False))

    dropped = connection.execute(
        "SELECT present, retired FROM items WHERE curriculum_id = ? AND item_id = ?",
        ("example", "dedupe"),
    ).fetchone()
    assert dropped is not None
    assert tuple(dropped) == (0, 0)
    assert connection.execute("SELECT COUNT(*) FROM items").fetchone()[0] == 3
    assert (
        connection.execute(
            "SELECT present FROM evaluators WHERE curriculum_id = ? AND evaluator_id = ?",
            ("example", "style"),
        ).fetchone()[0]
        == 0
    )
    loaded = repo.curriculum("example")
    assert loaded is not None
    assert {item.id for item in loaded.items} == {"shout", "sum_evens"}
    assert [card.item for card in repo.cards("example")] == ["dedupe"]
    assert connection.execute("SELECT installed_at FROM curricula").fetchone()[0] == installed_at


def test_enrollment_round_trip_and_counts(repo: Repo, tmp_path: Path) -> None:
    root = tmp_path / "curricula" / "example"
    assert repo.curricula() == []
    repo.save_curriculum(build_curriculum(root))

    [record] = repo.curricula()
    assert not record.enrolled
    assert record.item_count == 3
    assert record.done_count == 0
    assert record.root == root

    repo.set_enrolled("example", True)
    assert repo.curricula()[0].enrolled

    repo.save_card(build_card("shout"))
    [record] = repo.curricula()
    assert record.item_count == 3
    assert record.done_count == 1

    repo.set_enrolled("example", False)
    assert not repo.curricula()[0].enrolled
    assert repo.history(20) == []


def test_duplicate_external_id_is_rejected(repo: Repo, tmp_path: Path) -> None:
    original = build_curriculum(tmp_path / "curricula" / "example")
    repo.save_curriculum(original)
    duplicate = replace(
        original,
        items=(
            original.items[0],
            replace(original.items[1], external_id=original.items[0].external_id),
        ),
    )
    with pytest.raises(sqlite3.IntegrityError):
        repo.save_curriculum(duplicate)
    assert repo.curriculum("example") == original


def test_foreign_key_violation_is_rejected(
    repo: Repo, connection: sqlite3.Connection, tmp_path: Path
) -> None:
    repo.save_curriculum(build_curriculum(tmp_path / "curricula" / "example"))
    assert connection.execute("PRAGMA foreign_keys").fetchone()[0] == 1
    with pytest.raises(sqlite3.IntegrityError):
        repo.save_card(build_card("missing"))


def test_cards_round_trip_and_preserve_timezone(repo: Repo, tmp_path: Path) -> None:
    repo.save_curriculum(build_curriculum(tmp_path / "curricula" / "example"))
    offset = timezone(timedelta(hours=5, minutes=30))
    card = build_card("shout", due_at=datetime(2026, 11, 2, 9, 30, tzinfo=offset))

    repo.save_card(card)

    [stored] = repo.cards("example")
    assert stored == card
    assert stored.due_at.utcoffset() == timedelta(hours=5, minutes=30)
    assert stored.created_at == card.created_at


def test_fresh_database_is_version_six_with_the_session_schema(tmp_path: Path) -> None:
    with closing(sqlite3.connect(tmp_path / "dojo.db")) as conn:
        initialize(conn)
        version = conn.execute("PRAGMA user_version").fetchone()[0]
        tables = {
            row[0] for row in conn.execute("SELECT name FROM sqlite_master WHERE type = 'table'")
        }
        columns = {
            table: {row[1] for row in conn.execute(f"PRAGMA table_info({table})")}
            for table in ("sessions", "session_turns", "ai_calls", "reviews", "curricula")
        }

    assert SCHEMA_VERSION == 6
    assert version == 6
    assert tables >= TABLES
    assert {"agents_json", "reflection_json"} <= columns["curricula"]
    assert {"mode"} <= columns["sessions"]
    assert {"session_turns", "session_discussion", "session_snapshots"} <= tables
    assert {
        "session_id",
        "curriculum_id",
        "item_id",
        "kind",
        "phase",
        "started_at",
        "ended_at",
        "status",
        "workspace",
        "check_output",
        "hint_level",
    } <= columns["sessions"]
    assert columns["session_turns"] == {
        "session_id",
        "turn_id",
        "role",
        "content",
        "created_at",
    }
    assert columns["ai_calls"] == {
        "call_id",
        "session_id",
        "purpose",
        "provider",
        "model",
        "prompt_sha256",
        "latency_ms",
        "prompt_tokens",
        "completion_tokens",
        "created_at",
    }
    assert columns["reviews"] == {"attempt_id", "agent", "content", "created_at"}


def test_version_one_database_upgrades_and_preserves_sessions(tmp_path: Path) -> None:
    with closing(sqlite3.connect(tmp_path / "old.db")) as conn:
        conn.execute(V1_SESSIONS_DDL)
        conn.execute(V3_CURRICULA_DDL)
        conn.execute(
            "INSERT INTO sessions VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (
                "legacy",
                "example",
                "shout",
                "solve",
                "solving",
                STARTED_AT.isoformat(),
                None,
                "active",
            ),
        )
        conn.execute("PRAGMA user_version = 1")
        conn.commit()

        initialize(conn)
        initialize(conn)

        version = conn.execute("PRAGMA user_version").fetchone()[0]
        columns = {row[1] for row in conn.execute("PRAGMA table_info(sessions)")}
        row = conn.execute(
            "SELECT session_id, workspace, check_output, hint_level FROM sessions"
        ).fetchone()
        assert row is not None
        preserved = tuple(row)

    assert version == 6
    assert {"workspace", "check_output", "hint_level", "mode"} <= columns
    assert preserved == ("legacy", None, None, 0)


def test_version_two_database_upgrades_to_v6_and_preserves_rows(tmp_path: Path) -> None:
    with closing(sqlite3.connect(tmp_path / "v2.db")) as conn:
        for statement in V2_SCHEMA_DDL:
            conn.execute(statement)
        conn.execute(V3_CURRICULA_DDL)
        conn.execute(
            "INSERT INTO sessions VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                "legacy",
                "example",
                "shout",
                "solve",
                "solving",
                STARTED_AT.isoformat(),
                None,
                "active",
                "/work/example",
                "3 passed",
            ),
        )
        conn.execute(
            "INSERT INTO attempts VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                "legacy-attempt",
                "legacy",
                "example",
                "shout",
                "solve",
                1,
                SUBMITTED_AT.isoformat(),
                1800.0,
                1,
                3,
                "pass",
                '{"approach":"iterative"}',
            ),
        )
        conn.execute(
            "INSERT INTO cards VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                "example",
                "shout",
                2.5,
                4.0,
                3,
                1,
                datetime(2026, 10, 30, 9, 0, tzinfo=UTC).isoformat(),
                STARTED_AT.isoformat(),
                STARTED_AT.isoformat(),
            ),
        )
        conn.execute("PRAGMA user_version = 2")
        conn.commit()

        initialize(conn)
        initialize(conn)

        version = conn.execute("PRAGMA user_version").fetchone()[0]
        tables = {
            row[0] for row in conn.execute("SELECT name FROM sqlite_master WHERE type = 'table'")
        }
        columns = {row[1] for row in conn.execute("PRAGMA table_info(sessions)")}
        session = conn.execute(
            "SELECT session_id, workspace, check_output, hint_level FROM sessions"
        ).fetchone()
        attempt = conn.execute(
            "SELECT attempt_id, session_id, hint_count, outcome FROM attempts"
        ).fetchone()
        card = conn.execute("SELECT curriculum_id, item_id, reps, due_at FROM cards").fetchone()
        turn_fk = conn.execute(
            'SELECT "table", "from", "to", on_delete '
            "FROM pragma_foreign_key_list('session_turns')"
        ).fetchone()

    assert version == 6
    assert {"session_turns", "session_discussion", "session_snapshots", "ai_calls"} <= tables
    assert "hint_level" in columns
    assert tuple(session) == ("legacy", "/work/example", "3 passed", 0)
    assert tuple(attempt) == ("legacy-attempt", "legacy", 1, "pass")
    assert tuple(card) == (
        "example",
        "shout",
        3,
        datetime(2026, 10, 30, 9, 0, tzinfo=UTC).isoformat(),
    )
    assert tuple(turn_fk) == ("sessions", "session_id", "session_id", "CASCADE")


def test_version_three_database_upgrades_to_v6_and_keeps_curricula(tmp_path: Path) -> None:
    with closing(sqlite3.connect(tmp_path / "v3.db")) as conn:
        for statement in V2_SCHEMA_DDL:
            conn.execute(statement)
        conn.execute(V3_CURRICULA_DDL)
        conn.execute(
            "INSERT INTO curricula VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                "legacy",
                "Legacy",
                "0.1.0",
                "local",
                "CC0-1.0",
                "/curricula/legacy",
                "sha256:legacy",
                STARTED_AT.isoformat(),
                None,
                '{"topic":"Module","item":"Exercise","outline":"Path","difficulty":[]}',
                None,
                "{}",
                "[]",
                "{}",
            ),
        )
        conn.execute("PRAGMA user_version = 3")
        conn.commit()

        initialize(conn)
        initialize(conn)

        version = conn.execute("PRAGMA user_version").fetchone()[0]
        columns = {row[1] for row in conn.execute("PRAGMA table_info(curricula)")}
        row = conn.execute("SELECT curriculum_id, title, agents_json FROM curricula").fetchone()

    assert version == SCHEMA_VERSION == 6
    assert {"agents_json", "reflection_json"} <= columns
    assert tuple(row) == ("legacy", "Legacy", "{}")


def test_session_round_trips_workspace_check_output_and_timezone(
    repo: Repo, tmp_path: Path
) -> None:
    seed_curriculum(repo, tmp_path)
    offset = timezone(timedelta(hours=5, minutes=30))
    session = build_session(
        started_at=datetime(2026, 10, 27, 9, 0, tzinfo=offset),
        workspace=tmp_path / "workbench" / "example" / "shout" / "session-1",
        check_output="3 passed, 0 failed",
    )

    repo.save_session(session)

    stored = repo.active_session("example")
    assert stored is not None
    assert stored == session
    assert stored.workspace == session.workspace
    assert stored.check_output == "3 passed, 0 failed"
    assert stored.started_at.utcoffset() == timedelta(hours=5, minutes=30)


def test_session_round_trips_null_item_workspace_and_check_output(
    repo: Repo, tmp_path: Path
) -> None:
    seed_curriculum(repo, tmp_path)
    session = build_session(item=None)

    repo.save_session(session)

    assert repo.active_session("example") == session


def test_save_session_upserts_by_id(
    repo: Repo, connection: sqlite3.Connection, tmp_path: Path
) -> None:
    seed_curriculum(repo, tmp_path)
    workspace = tmp_path / "workbench" / "example" / "shout" / "session-1"
    repo.save_session(build_session(workspace=workspace))
    completed = build_session(
        status=Status.COMPLETED,
        phase=Phase.POST_SOLVE,
        ended_at=SUBMITTED_AT,
        workspace=workspace,
        check_output="3 passed",
    )

    repo.save_session(completed)

    rows = connection.execute(
        "SELECT status, phase, ended_at, workspace, check_output FROM sessions"
    ).fetchall()
    assert [tuple(row) for row in rows] == [
        ("completed", "post_solve", SUBMITTED_AT.isoformat(), str(workspace), "3 passed")
    ]
    assert repo.active_session("example") is None


def test_latest_active_session_wins(repo: Repo, tmp_path: Path) -> None:
    seed_curriculum(repo, tmp_path)
    repo.save_session(build_session("old", started_at=STARTED_AT))
    repo.save_session(
        build_session(
            "done",
            status=Status.COMPLETED,
            started_at=STARTED_AT + timedelta(hours=1),
            ended_at=SUBMITTED_AT,
        )
    )
    repo.save_session(
        build_session(
            "left",
            status=Status.ABANDONED,
            started_at=STARTED_AT + timedelta(hours=2),
            ended_at=SUBMITTED_AT,
        )
    )
    repo.save_session(build_session("new", started_at=STARTED_AT + timedelta(hours=3)))

    active = repo.active_session("example")

    assert active is not None
    assert active.id == "new"
    assert repo.active_session("missing") is None


def test_active_session_ties_break_on_session_id(repo: Repo, tmp_path: Path) -> None:
    seed_curriculum(repo, tmp_path)
    repo.save_session(build_session("session-a"))
    repo.save_session(build_session("session-b"))

    active = repo.active_session("example")

    assert active is not None
    assert active.id == "session-b"


def test_session_for_an_unknown_item_is_rejected(
    repo: Repo, connection: sqlite3.Connection, tmp_path: Path
) -> None:
    seed_curriculum(repo, tmp_path)

    with pytest.raises(sqlite3.IntegrityError):
        repo.save_session(build_session(item="missing"))

    assert connection.execute("SELECT COUNT(*) FROM sessions").fetchone()[0] == 0


def test_save_submission_records_session_attempt_files_evidence_and_card(
    repo: Repo, connection: sqlite3.Connection, tmp_path: Path
) -> None:
    seed_curriculum(repo, tmp_path)
    workspace = tmp_path / "workbench" / "example" / "shout" / "session-1"
    active = build_session(workspace=workspace)
    repo.save_session(active)
    completed = replace(
        active,
        status=Status.COMPLETED,
        phase=Phase.POST_SOLVE,
        ended_at=SUBMITTED_AT,
        check_output="3 passed, 0 failed",
    )
    attempt = build_attempt()
    files = (
        SubmissionFile(path="solution.py", content="def shout(x):\n    return x.upper()\n"),
        SubmissionFile(path="notes/readme.md", content="héllo\n"),
    )
    evidence = (
        build_evidence("visible"),
        build_evidence(
            "style",
            assurance=Assurance.JUDGED,
            outcome=Outcome.PARTIAL,
            score=0.5,
            summary="cramped style",
        ),
    )
    card = build_card("shout")

    repo.save_submission(completed, attempt, files, evidence, card)

    assert repo.active_session("example") is None
    session_row = connection.execute(
        "SELECT status, phase, ended_at, workspace, check_output FROM sessions"
    ).fetchone()
    assert session_row is not None
    assert tuple(session_row) == (
        "completed",
        "post_solve",
        SUBMITTED_AT.isoformat(),
        str(workspace),
        "3 passed, 0 failed",
    )

    attempt_row = connection.execute("SELECT * FROM attempts").fetchone()
    assert attempt_row is not None
    assert attempt_row["attempt_id"] == "attempt-1"
    assert attempt_row["session_id"] == "session-1"
    assert attempt_row["item_id"] == "shout"
    assert attempt_row["revision"] == 1
    assert attempt_row["grade"] == 3
    assert attempt_row["outcome"] == "pass"
    assert attempt_row["claims_json"] == '{"approach":"iterative"}'

    stored_files = {
        row["path"]: (row["revision"], row["content"], row["sha256"])
        for row in connection.execute("SELECT path, revision, content, sha256 FROM attempt_files")
    }
    assert stored_files == {
        file.path: (
            attempt.revision,
            file.content,
            hashlib.sha256(file.content.encode("utf-8")).hexdigest(),
        )
        for file in files
    }

    stored_evidence = {
        row["evidence_id"]: (
            row["evaluator_id"],
            row["assurance"],
            row["outcome"],
            row["score"],
            row["summary"],
            row["details_json"],
            row["produced_at"],
        )
        for row in connection.execute("SELECT * FROM evidence")
    }
    assert stored_evidence == {
        "attempt-1:visible": (
            "visible",
            "machine",
            "pass",
            1.0,
            "5/5 cases",
            '{"passed":5,"total":5}',
            SUBMITTED_AT.isoformat(),
        ),
        "attempt-1:style": (
            "style",
            "judged",
            "partial",
            0.5,
            "cramped style",
            '{"passed":5,"total":5}',
            SUBMITTED_AT.isoformat(),
        ),
    }

    [record] = repo.history(10)
    assert record == SessionRecord(
        id="session-1",
        attempt_id="attempt-1",
        curriculum="example",
        item="shout",
        item_title="Shout",
        kind=AttemptKind.SOLVE,
        submitted_at=SUBMITTED_AT,
        grade=3,
        outcome=Outcome.PASS,
    )
    assert repo.cards("example") == [card]
    assert repo.curricula()[0].done_count == 1


def test_unresolved_submission_records_attempt_without_touching_cards(
    repo: Repo, connection: sqlite3.Connection, tmp_path: Path
) -> None:
    seed_curriculum(repo, tmp_path)
    existing = build_card("dedupe")
    repo.save_card(existing)
    active = build_session()
    repo.save_session(active)
    completed = replace(
        active,
        status=Status.COMPLETED,
        phase=Phase.POST_SOLVE,
        ended_at=SUBMITTED_AT,
        check_output="evaluator failed",
    )
    attempt = build_attempt(grade=None, outcome=Outcome.UNRESOLVED)

    repo.save_submission(
        completed,
        attempt,
        (SubmissionFile(path="solution.py", content="print(1)\n"),),
        (build_evidence(outcome=Outcome.ERROR, score=None, summary="tool failed"),),
        None,
    )

    assert repo.cards("example") == [existing]
    assert repo.curricula()[0].done_count == 1
    [record] = repo.history(10)
    assert record.grade is None
    assert record.outcome is Outcome.UNRESOLVED
    assert connection.execute("SELECT COUNT(*) FROM attempts").fetchone()[0] == 1
    assert connection.execute("SELECT COUNT(*) FROM attempt_files").fetchone()[0] == 1
    assert connection.execute("SELECT COUNT(*) FROM evidence").fetchone()[0] == 1


def test_failed_submission_rolls_back_the_whole_write(
    repo: Repo, connection: sqlite3.Connection, tmp_path: Path
) -> None:
    seed_curriculum(repo, tmp_path)
    workspace = tmp_path / "workbench" / "example" / "shout" / "session-1"
    active = build_session(workspace=workspace)
    repo.save_session(active)
    completed = replace(
        active,
        status=Status.COMPLETED,
        phase=Phase.POST_SOLVE,
        ended_at=SUBMITTED_AT,
        check_output="3 passed",
    )
    duplicate_evidence = (build_evidence("visible"), build_evidence("visible"))

    with pytest.raises(sqlite3.IntegrityError):
        repo.save_submission(
            completed,
            build_attempt(),
            (SubmissionFile(path="solution.py", content="print(1)\n"),),
            duplicate_evidence,
            build_card("shout"),
        )

    assert repo.active_session("example") == active
    assert repo.cards("example") == []
    assert repo.history(10) == []
    assert connection.execute("SELECT COUNT(*) FROM sessions").fetchone()[0] == 1
    for table in ("attempts", "attempt_files", "evidence", "cards"):
        count = connection.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
        assert count == 0


def test_duplicate_attempt_id_is_rejected_and_rolled_back(repo: Repo, tmp_path: Path) -> None:
    seed_curriculum(repo, tmp_path)
    first = build_session("first")
    repo.save_session(first)
    repo.save_submission(
        replace(first, status=Status.COMPLETED, ended_at=SUBMITTED_AT),
        build_attempt("attempt-1", session_id="first"),
        (),
        (),
        None,
    )
    second = build_session("second")
    repo.save_session(second)

    with pytest.raises(sqlite3.IntegrityError):
        repo.save_submission(
            replace(second, status=Status.COMPLETED, ended_at=SUBMITTED_AT),
            build_attempt("attempt-1", session_id="second"),
            (),
            (),
            None,
        )

    [record] = repo.history(10)
    assert record.id == "first"
    assert repo.active_session("example") == second


def test_session_hint_level_round_trips_through_save_and_active(repo: Repo, tmp_path: Path) -> None:
    seed_curriculum(repo, tmp_path)
    session = build_session(hint_level=2)

    repo.save_session(session)

    stored = repo.active_session("example")
    assert stored is not None
    assert stored.hint_level == 2
    assert stored == session

    repo.save_session(replace(session, hint_level=3))

    updated = repo.active_session("example")
    assert updated is not None
    assert updated.hint_level == 3


def test_save_submission_keeps_the_session_hint_level(
    repo: Repo, connection: sqlite3.Connection, tmp_path: Path
) -> None:
    seed_curriculum(repo, tmp_path)
    active = build_session(hint_level=2)
    repo.save_session(active)
    completed = replace(
        active,
        status=Status.COMPLETED,
        phase=Phase.POST_SOLVE,
        ended_at=SUBMITTED_AT,
    )

    repo.save_submission(completed, build_attempt(), (), (), None)

    row = connection.execute("SELECT status, hint_level FROM sessions").fetchone()
    assert row is not None
    assert tuple(row) == ("completed", 2)


def test_turns_append_in_insertion_order(
    repo: Repo, connection: sqlite3.Connection, tmp_path: Path
) -> None:
    seed_curriculum(repo, tmp_path)
    repo.save_session(build_session())
    first = build_turn("student", "How do I start?", STARTED_AT)
    third = build_turn("student", "What next?", STARTED_AT + timedelta(minutes=2))
    second = build_turn("tutor", "Try a loop.", STARTED_AT + timedelta(minutes=1))

    for turn in (first, third, second):
        repo.save_turn("session-1", turn)

    assert repo.turns("session-1") == [first, third, second]
    turn_ids = [
        row["turn_id"]
        for row in connection.execute("SELECT turn_id FROM session_turns ORDER BY turn_id")
    ]
    assert turn_ids == [1, 2, 3]

    fourth = build_turn("tutor", "Then return.", STARTED_AT + timedelta(minutes=3))
    repo.save_turn("session-1", fourth)

    assert repo.turns("session-1")[-1] == fourth
    assert repo.turns("missing") == []


def test_turns_cascade_when_the_session_is_deleted(
    repo: Repo, connection: sqlite3.Connection, tmp_path: Path
) -> None:
    seed_curriculum(repo, tmp_path)
    repo.save_session(build_session())
    repo.save_turn("session-1", build_turn())

    with connection:
        connection.execute("DELETE FROM sessions WHERE session_id = ?", ("session-1",))

    assert repo.turns("session-1") == []
    assert connection.execute("SELECT COUNT(*) FROM session_turns").fetchone()[0] == 0


def test_a_turn_with_an_unknown_role_is_rejected(
    repo: Repo, connection: sqlite3.Connection, tmp_path: Path
) -> None:
    seed_curriculum(repo, tmp_path)
    repo.save_session(build_session())

    with pytest.raises(sqlite3.IntegrityError):
        connection.execute(
            "INSERT INTO session_turns "
            "(session_id, turn_id, role, content, created_at) "
            "VALUES (?, ?, ?, ?, ?)",
            ("session-1", 1, "system", "ignored", STARTED_AT.isoformat()),
        )
    connection.rollback()

    assert repo.turns("session-1") == []


def test_ai_calls_round_trip_including_null_session_and_null_tokens(
    repo: Repo, connection: sqlite3.Connection
) -> None:
    linked = build_ai_call()
    anonymous = build_ai_call(
        purpose="auditor",
        session_id=None,
        prompt_tokens=None,
        completion_tokens=None,
        created_at=STARTED_AT,
    )

    repo.save_ai_call(linked)
    repo.save_ai_call(anonymous)

    rows = connection.execute("SELECT * FROM ai_calls ORDER BY call_id").fetchall()
    assert [tuple(row) for row in rows] == [
        (
            1,
            "session-1",
            "tutor",
            "deepseek",
            "deepseek-chat",
            "a" * 64,
            850,
            120,
            40,
            SUBMITTED_AT.isoformat(),
        ),
        (
            2,
            None,
            "auditor",
            "deepseek",
            "deepseek-chat",
            "a" * 64,
            850,
            None,
            None,
            STARTED_AT.isoformat(),
        ),
    ]


def test_reviews_round_trip_and_a_second_save_replaces_the_first(
    repo: Repo, connection: sqlite3.Connection, tmp_path: Path
) -> None:
    seed_curriculum(repo, tmp_path)
    session = build_session()
    repo.save_session(session)
    repo.save_submission(
        replace(
            session,
            status=Status.COMPLETED,
            phase=Phase.POST_SOLVE,
            ended_at=SUBMITTED_AT,
        ),
        build_attempt(),
        (),
        (),
        None,
    )
    first = Review(agent="reviewer", content="Solid solution.", created_at=SUBMITTED_AT)

    assert repo.save_review("attempt-1", first) is None
    [stored] = connection.execute("SELECT * FROM reviews").fetchall()
    assert tuple(stored) == (
        "attempt-1",
        "reviewer",
        "Solid solution.",
        SUBMITTED_AT.isoformat(),
    )

    second = Review(
        agent="reviewer",
        content="Revised review.",
        created_at=SUBMITTED_AT + timedelta(minutes=1),
    )
    repo.save_review("attempt-1", second)

    rows = connection.execute(
        "SELECT attempt_id, agent, content, created_at FROM reviews"
    ).fetchall()
    assert [tuple(row) for row in rows] == [
        (
            "attempt-1",
            "reviewer",
            "Revised review.",
            (SUBMITTED_AT + timedelta(minutes=1)).isoformat(),
        )
    ]


def test_reflection_questions_round_trip(repo: Repo, tmp_path: Path) -> None:
    from dataclasses import replace

    from dojo.domain.catalog import ReflectionQuestion

    original = replace(
        build_curriculum(tmp_path / "curricula" / "example"),
        reflection=(
            ReflectionQuestion(id="time_complexity", prompt="Time?"),
            ReflectionQuestion(id="space_complexity", prompt="Space?"),
        ),
    )

    repo.save_curriculum(original)
    stored = repo.curriculum("example")

    assert stored is not None
    assert stored.reflection == original.reflection

import sqlite3
from collections.abc import Iterator
from contextlib import closing
from dataclasses import replace
from datetime import UTC, datetime, timedelta, timezone
from pathlib import Path

import pytest

from dojo.adapters.sqlite import SchemaVersionError, SqliteRepo, connect, initialize
from dojo.adapters.sqlite.schema import SCHEMA_VERSION
from dojo.app.ports import Repo
from dojo.domain.catalog import (
    Aliases,
    Capability,
    Curriculum,
    Display,
    Evaluator,
    Item,
    ServerSpec,
    Topic,
)
from dojo.domain.ids import Assurance
from dojo.domain.learning import Card

TABLES = {
    "attempt_files",
    "attempts",
    "cards",
    "curricula",
    "evaluators",
    "evidence",
    "items",
    "reviews",
    "sessions",
    "topics",
}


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

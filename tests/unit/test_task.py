"""Choosing a task: a due card first, the next item second, nothing third."""

from datetime import UTC, datetime, timedelta
from pathlib import Path

from dojo.domain.catalog import Curriculum, Display, Item, Topic
from dojo.domain.ids import AttemptKind, CurriculumId, ItemId
from dojo.domain.learning import Card
from dojo.domain.task import choose_task

NOW = datetime(2026, 10, 27, 9, 0, tzinfo=UTC)
PAST = NOW - timedelta(days=1)
FUTURE = NOW + timedelta(days=1)
CURRICULUM: CurriculumId = "example"


def _item(item_id: ItemId, position: int, retired: bool = False) -> Item:
    return Item(
        id=item_id,
        topic="basics",
        title=item_id.title(),
        difficulty=None,
        position=position,
        external_id=None,
        retired=retired,
        statement=Path("content") / item_id / "statement.md",
        workspace=Path("content") / item_id / "workspace",
        check=None,
        evaluators=(),
        claims=(),
    )


def _curriculum(items: tuple[Item, ...]) -> Curriculum:
    return Curriculum(
        id=CURRICULUM,
        title="Example",
        version="0.1.0",
        source="local",
        license="CC0-1.0",
        root=Path("/curriculum"),
        manifest_hash="0" * 64,
        topics=(Topic(id="basics", title="Basics", summary="", prereqs=(), position=0),),
        items=items,
        evaluators=(),
        display=Display(topic="Module", item="Exercise", outline="Path"),
        server=None,
        capabilities={},
        contracts=(),
    )


def _card(item: ItemId, due_at: datetime) -> Card:
    return Card(
        curriculum=CURRICULUM,
        item=item,
        stability=2.4,
        difficulty=4.93,
        reps=1,
        lapses=0,
        due_at=due_at,
        last_review_at=due_at - timedelta(days=2),
        created_at=due_at - timedelta(days=2),
    )


def test_a_due_card_is_a_warmup_before_the_next_item() -> None:
    curriculum = _curriculum((_item("shout", 0), _item("dedupe", 1)))

    choice = choose_task(curriculum, [_card("dedupe", PAST)], NOW)

    assert choice is not None
    assert choice.item.id == "dedupe"
    assert choice.kind is AttemptKind.WARMUP


def test_the_earliest_due_card_wins() -> None:
    curriculum = _curriculum((_item("shout", 0), _item("dedupe", 1)))
    cards = [_card("shout", PAST), _card("dedupe", PAST + timedelta(hours=2))]

    choice = choose_task(curriculum, cards, NOW)

    assert choice is not None
    assert choice.item.id == "shout"
    assert choice.kind is AttemptKind.WARMUP


def test_the_next_item_is_a_solve_when_no_card_is_due() -> None:
    curriculum = _curriculum((_item("shout", 0), _item("dedupe", 1)))
    cards = [_card("dedupe", FUTURE)]

    choice = choose_task(curriculum, cards, NOW)

    assert choice is not None
    assert choice.item.id == "shout"
    assert choice.kind is AttemptKind.SOLVE


def test_nothing_to_practise_is_none() -> None:
    curriculum = _curriculum((_item("shout", 0),))

    assert choose_task(curriculum, [_card("shout", FUTURE)], NOW) is None


def test_retired_and_missing_due_cards_are_skipped() -> None:
    curriculum = _curriculum((_item("gone", 0, retired=True), _item("shout", 1)))
    cards = [_card("gone", PAST), _card("ghost", PAST)]

    choice = choose_task(curriculum, cards, NOW)

    assert choice is not None
    assert choice.item.id == "shout"
    assert choice.kind is AttemptKind.SOLVE


def test_a_curriculum_with_only_retired_and_missing_cards_has_no_task() -> None:
    curriculum = _curriculum((_item("gone", 0, retired=True),))
    cards = [_card("gone", PAST), _card("ghost", PAST)]

    assert choose_task(curriculum, cards, NOW) is None

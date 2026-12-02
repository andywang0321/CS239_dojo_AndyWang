from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from dojo.domain.catalog import Curriculum, Display, Item, Topic
from dojo.domain.ids import CurriculumId, ItemId, TopicId
from dojo.domain.learning import Card
from dojo.domain.progress import (
    ItemStatus,
    Progress,
    build_progress,
    daily_plan,
    next_item,
)

NOW = datetime(2026, 1, 1, 9, 0, tzinfo=UTC)
FUTURE = NOW + timedelta(days=2)
EARLIER = NOW - timedelta(days=2)
LATER_PAST = NOW - timedelta(days=1)
CURRICULUM: CurriculumId = "example"


def _topic(topic_id: TopicId, position: int, prereqs: tuple[TopicId, ...] = ()) -> Topic:
    return Topic(
        id=topic_id,
        title=topic_id.title(),
        summary="",
        prereqs=prereqs,
        position=position,
    )


def _item(item_id: ItemId, topic: TopicId, position: int, retired: bool = False) -> Item:
    return Item(
        id=item_id,
        topic=topic,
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


def _curriculum(topics: tuple[Topic, ...], items: tuple[Item, ...]) -> Curriculum:
    return Curriculum(
        id=CURRICULUM,
        title="Example",
        version="0.1.0",
        source="local",
        license="CC0-1.0",
        root=Path("/curriculum"),
        manifest_hash="0" * 64,
        topics=topics,
        items=items,
        evaluators=(),
        display=Display(topic="Module", item="Exercise", outline="Path"),
        server=None,
        capabilities={},
        contracts=(),
    )


def _card(item: ItemId, due_at: datetime, curriculum: CurriculumId = CURRICULUM) -> Card:
    return Card(
        curriculum=curriculum,
        item=item,
        stability=2.4,
        difficulty=4.93,
        reps=1,
        lapses=0,
        due_at=due_at,
        last_review_at=due_at - timedelta(days=2),
        created_at=due_at - timedelta(days=2),
    )


def _linear() -> Curriculum:
    return _curriculum(
        (_topic("basics", 0), _topic("collections", 1, ("basics",))),
        (
            _item("shout", "basics", 0),
            _item("sum_evens", "basics", 1),
            _item("dedupe", "collections", 0),
        ),
    )


def _roadmap() -> Curriculum:
    return _curriculum(
        (
            _topic("basics", 0),
            _topic("advanced", 1, ("basics",)),
            _topic("extras", 2),
        ),
        (
            _item("b1", "basics", 0),
            _item("b2", "basics", 1),
            _item("b3", "basics", 2, retired=True),
            _item("b4", "basics", 3),
            _item("a1", "advanced", 0),
            _item("e1", "extras", 0),
        ),
    )


def _statuses(progress: Progress) -> dict[ItemId, ItemStatus]:
    return {entry.item.id: entry.status for topic in progress.topics for entry in topic.items}


def test_next_item_starts_at_the_first_item_of_the_first_topic() -> None:
    curriculum = _linear()

    next_up = next_item(curriculum, [], NOW)

    assert next_up is not None
    assert next_up.id == "shout"


def test_next_item_skips_retired_items_and_items_with_cards() -> None:
    curriculum = _curriculum(
        (_topic("basics", 0), _topic("collections", 1, ("basics",))),
        (
            _item("shout", "basics", 0),
            _item("sum_evens", "basics", 1, retired=True),
            _item("dedupe", "collections", 0),
        ),
    )

    next_up = next_item(curriculum, [_card("shout", FUTURE)], NOW)

    assert next_up is not None
    assert next_up.id == "dedupe"


def test_next_item_is_none_when_every_topic_is_complete() -> None:
    curriculum = _linear()
    cards = [
        _card("shout", FUTURE),
        _card("sum_evens", FUTURE),
        _card("dedupe", FUTURE),
    ]

    assert next_item(curriculum, cards, NOW) is None


def test_cards_from_another_curriculum_do_not_mark_items_done() -> None:
    curriculum = _linear()
    cards = [_card("shout", FUTURE, curriculum="other")]

    next_up = next_item(curriculum, cards, NOW)

    assert next_up is not None
    assert next_up.id == "shout"
    assert build_progress(curriculum, cards, NOW).done == 0


def test_build_progress_reports_every_status_and_the_counts() -> None:
    curriculum = _roadmap()

    progress = build_progress(curriculum, [_card("b2", EARLIER), _card("b1", FUTURE)], NOW)

    assert progress.curriculum == CURRICULUM
    assert [topic.topic.id for topic in progress.topics] == [
        "basics",
        "advanced",
        "extras",
    ]
    assert _statuses(progress) == {
        "b1": ItemStatus.DONE,
        "b2": ItemStatus.DUE,
        "b3": ItemStatus.RETIRED,
        "b4": ItemStatus.NEXT,
        "a1": ItemStatus.LOCKED,
        "e1": ItemStatus.OPEN,
    }
    by_topic = {row.topic.id: row for row in progress.topics}
    assert [entry.item.id for entry in by_topic["basics"].items] == [
        "b1",
        "b2",
        "b3",
        "b4",
    ]
    assert by_topic["basics"].complete is False
    assert by_topic["basics"].unlocked is True
    assert by_topic["advanced"].complete is False
    assert by_topic["advanced"].unlocked is False
    assert by_topic["extras"].unlocked is True
    assert progress.done == 2
    assert progress.total == 5


def test_a_complete_topic_unlocks_its_dependent() -> None:
    curriculum = _roadmap()
    cards = [_card("b1", FUTURE), _card("b2", FUTURE), _card("b4", FUTURE)]

    progress = build_progress(curriculum, cards, NOW)
    by_topic = {row.topic.id: row for row in progress.topics}
    next_up = next_item(curriculum, cards, NOW)

    assert by_topic["basics"].complete is True
    assert by_topic["basics"].unlocked is True
    assert by_topic["advanced"].unlocked is True
    statuses = _statuses(progress)
    assert statuses["a1"] == ItemStatus.NEXT
    assert statuses["e1"] == ItemStatus.OPEN
    assert next_up is not None
    assert next_up.id == "a1"
    assert progress.done == 3
    assert progress.total == 5


def test_a_retired_item_stays_retired_even_with_a_card() -> None:
    curriculum = _roadmap()
    cards = [
        _card("b1", FUTURE),
        _card("b2", FUTURE),
        _card("b3", FUTURE),
        _card("b4", FUTURE),
    ]

    progress = build_progress(curriculum, cards, NOW)

    assert _statuses(progress)["b3"] == ItemStatus.RETIRED
    assert progress.done == 3
    assert progress.total == 5


def test_a_card_wins_over_a_locked_topic() -> None:
    curriculum = _roadmap()

    due = build_progress(curriculum, [_card("a1", EARLIER)], NOW)
    not_due = build_progress(curriculum, [_card("a1", FUTURE)], NOW)

    assert _statuses(due)["a1"] == ItemStatus.DUE
    assert _statuses(not_due)["a1"] == ItemStatus.DONE


def test_a_topic_holding_only_retired_items_is_complete() -> None:
    curriculum = _curriculum(
        (_topic("basics", 0), _topic("collections", 1, ("basics",))),
        (
            _item("old", "basics", 0, retired=True),
            _item("dedupe", "collections", 0),
        ),
    )

    progress = build_progress(curriculum, [], NOW)
    by_topic = {row.topic.id: row for row in progress.topics}

    assert by_topic["basics"].complete is True
    assert by_topic["collections"].unlocked is True
    assert _statuses(progress)["dedupe"] == ItemStatus.NEXT


def test_daily_plan_lists_due_cards_earliest_first_and_the_next_item() -> None:
    curriculum = _roadmap()
    cards = [
        _card("b1", FUTURE),
        _card("b2", EARLIER),
        _card("b4", LATER_PAST),
    ]

    plan = daily_plan(curriculum, cards, NOW)
    next_up = plan.next_item

    assert [card.item for card in plan.due] == ["b2", "b4"]
    assert next_up is not None
    assert next_up.id == "a1"


def test_daily_plan_only_serves_due_cards_for_present_non_retired_items() -> None:
    curriculum = _roadmap()
    cards = [
        _card("b3", EARLIER),
        _card("ghost", EARLIER),
        _card("b1", EARLIER),
    ]

    plan = daily_plan(curriculum, cards, NOW)

    assert [card.item for card in plan.due] == ["b1"]


def test_daily_plan_starts_at_the_first_item_when_nothing_is_due() -> None:
    plan = daily_plan(_linear(), [], NOW)
    next_up = plan.next_item

    assert plan.due == ()
    assert next_up is not None
    assert next_up.id == "shout"


def test_an_empty_curriculum_has_nothing_next_or_due() -> None:
    curriculum = _curriculum((), ())

    progress = build_progress(curriculum, [], NOW)
    plan = daily_plan(curriculum, [], NOW)

    assert next_item(curriculum, [], NOW) is None
    assert progress.topics == ()
    assert progress.done == 0
    assert progress.total == 0
    assert plan.due == ()
    assert plan.next_item is None


def test_progress_rejects_a_naive_now() -> None:
    curriculum = _linear()
    naive = datetime(2026, 1, 1, 9, 0)

    with pytest.raises(ValueError, match="timezone-aware"):
        next_item(curriculum, [], naive)
    with pytest.raises(ValueError, match="timezone-aware"):
        build_progress(curriculum, [], naive)
    with pytest.raises(ValueError, match="timezone-aware"):
        daily_plan(curriculum, [], naive)

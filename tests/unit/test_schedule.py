from datetime import UTC, datetime, timedelta
from typing import cast

import pytest

from dojo.domain.ids import CurriculumId, Grade, ItemId
from dojo.domain.learning import Card
from dojo.domain.schedule import (
    MAX_INTERVAL_DAYS,
    due_cards,
    is_due,
    new_card,
    review,
)

NOW = datetime(2026, 1, 1, 9, 0, tzinfo=UTC)
CURRICULUM: CurriculumId = "example"
ITEM: ItemId = "shout"


def _stored(item: ItemId, due_at: datetime) -> Card:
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


def _interval(card: Card) -> int:
    last_review = card.last_review_at
    assert last_review is not None
    return (card.due_at - last_review).days


@pytest.mark.parametrize(
    ("grade", "stability", "difficulty", "interval_days", "lapses"),
    [
        (1, 0.4, 6.81, 1, 1),
        (2, 0.6, 5.87, 1, 0),
        (3, 2.4, 4.93, 2, 0),
        (4, 5.8, 3.99, 6, 0),
    ],
)
def test_new_card_seeds_its_state_from_the_first_grade(
    grade: Grade,
    stability: float,
    difficulty: float,
    interval_days: int,
    lapses: int,
) -> None:
    card = new_card(CURRICULUM, ITEM, grade, NOW)

    assert card.curriculum == CURRICULUM
    assert card.item == ITEM
    assert card.stability == pytest.approx(stability)
    assert card.difficulty == pytest.approx(difficulty)
    assert card.reps == 1
    assert card.lapses == lapses
    assert card.last_review_at == NOW
    assert card.created_at == NOW
    assert card.due_at == NOW + timedelta(days=interval_days)


def test_review_uses_the_elapsed_time_for_retrievability() -> None:
    base = Card(
        curriculum=CURRICULUM,
        item=ITEM,
        stability=10.0,
        difficulty=5.0,
        reps=3,
        lapses=0,
        due_at=NOW + timedelta(days=10),
        last_review_at=NOW,
        created_at=NOW - timedelta(days=20),
    )

    immediate = review(base, 3, NOW)
    at_due = review(base, 3, NOW + timedelta(days=10))

    # R = 1 right after a review, so a successful review cannot grow stability then.
    assert immediate.stability == pytest.approx(base.stability)
    assert at_due.stability > base.stability
    assert at_due.due_at > immediate.due_at


@pytest.mark.parametrize("grade", [3, 4])
def test_successful_reviews_grow_the_interval(grade: Grade) -> None:
    card = new_card(CURRICULUM, ITEM, grade, NOW)
    intervals = [_interval(card)]
    for _ in range(2):
        card = review(card, grade, card.due_at)
        intervals.append(_interval(card))

    assert intervals[0] < intervals[1] < intervals[2]


def test_review_uses_created_at_when_no_review_was_recorded() -> None:
    blank = Card(
        curriculum=CURRICULUM,
        item=ITEM,
        stability=2.4,
        difficulty=4.93,
        reps=0,
        lapses=0,
        due_at=NOW,
        last_review_at=None,
        created_at=NOW - timedelta(days=2),
    )
    anchored = Card(
        curriculum=CURRICULUM,
        item=ITEM,
        stability=2.4,
        difficulty=4.93,
        reps=1,
        lapses=0,
        due_at=NOW,
        last_review_at=NOW - timedelta(days=2),
        created_at=NOW - timedelta(days=2),
    )

    assert review(blank, 3, NOW).stability == pytest.approx(review(anchored, 3, NOW).stability)
    assert review(blank, 3, NOW).stability > blank.stability


def test_a_lapse_counts_and_schedules_sooner_than_a_pass() -> None:
    base = new_card(CURRICULUM, ITEM, 3, NOW)

    failed = review(base, 1, base.due_at)
    passed = review(base, 3, base.due_at)

    assert base.lapses == 0
    assert failed.lapses == 1
    assert passed.lapses == 0
    assert failed.reps == passed.reps == 2
    assert failed.stability < passed.stability
    assert failed.due_at < passed.due_at


def test_repeated_lapses_never_push_stability_below_the_floor() -> None:
    card = new_card(CURRICULUM, ITEM, 1, NOW)
    stabilities = [card.stability]
    for _ in range(6):
        card = review(card, 1, NOW)
        stabilities.append(card.stability)

    assert stabilities == sorted(stabilities, reverse=True)
    assert all(stability >= 0.1 for stability in stabilities)
    assert min(stabilities) == pytest.approx(0.1)


def test_review_keeps_the_card_identity_and_records_the_review() -> None:
    base = new_card(CURRICULUM, ITEM, 3, NOW)
    reviewed = review(base, 3, base.due_at)

    assert reviewed.curriculum == base.curriculum
    assert reviewed.item == base.item
    assert reviewed.created_at == base.created_at
    assert reviewed.last_review_at == base.due_at
    assert reviewed.reps == base.reps + 1


def test_is_due_compares_the_due_moment_with_now() -> None:
    card = new_card(CURRICULUM, ITEM, 3, NOW)

    assert not is_due(card, NOW)
    assert is_due(card, card.due_at)
    assert not is_due(card, card.due_at - timedelta(microseconds=1))


def test_due_cards_are_sorted_and_exclude_the_future() -> None:
    cards = [
        _stored("b", NOW + timedelta(days=2)),
        _stored("a", NOW),
        _stored("c", NOW + timedelta(days=1)),
        _stored("z", NOW + timedelta(days=9)),
    ]

    due = due_cards(cards, NOW + timedelta(days=2))

    assert [card.item for card in due] == ["a", "c", "b"]


def test_due_cards_break_ties_on_item_id() -> None:
    cards = [_stored("b", NOW), _stored("a", NOW)]

    assert [card.item for card in due_cards(cards, NOW)] == ["a", "b"]


def test_the_interval_never_exceeds_the_year_ceiling() -> None:
    assert MAX_INTERVAL_DAYS == 365
    card = Card(
        curriculum=CURRICULUM,
        item=ITEM,
        stability=1000.0,
        difficulty=5.0,
        reps=10,
        lapses=0,
        due_at=NOW - timedelta(days=1),
        last_review_at=NOW - timedelta(days=100),
        created_at=NOW - timedelta(days=400),
    )

    reviewed = review(card, 3, NOW)

    assert reviewed.stability > card.stability
    assert reviewed.due_at == NOW + timedelta(days=MAX_INTERVAL_DAYS)


def test_naive_datetimes_are_rejected() -> None:
    naive = datetime(2026, 1, 1, 9, 0)
    card = new_card(CURRICULUM, ITEM, 3, NOW)

    with pytest.raises(ValueError, match="timezone-aware"):
        new_card(CURRICULUM, ITEM, 3, naive)
    with pytest.raises(ValueError, match="timezone-aware"):
        review(card, 3, naive)
    with pytest.raises(ValueError, match="timezone-aware"):
        is_due(card, naive)
    with pytest.raises(ValueError, match="timezone-aware"):
        due_cards([], naive)


def test_a_card_with_a_naive_due_moment_is_rejected() -> None:
    naive_card = Card(
        curriculum=CURRICULUM,
        item=ITEM,
        stability=2.4,
        difficulty=4.93,
        reps=1,
        lapses=0,
        due_at=datetime(2026, 1, 1, 9, 0),
        last_review_at=None,
        created_at=NOW,
    )

    with pytest.raises(ValueError, match="timezone-aware"):
        is_due(naive_card, NOW)


def test_grades_outside_one_to_four_are_rejected() -> None:
    card = new_card(CURRICULUM, ITEM, 3, NOW)

    with pytest.raises(ValueError, match="grade"):
        new_card(CURRICULUM, ITEM, cast(Grade, 0), NOW)
    with pytest.raises(ValueError, match="grade"):
        review(card, cast(Grade, 5), NOW)

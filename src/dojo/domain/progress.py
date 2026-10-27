"""Pure projections of the catalog and the cards: what is done, next and due.

Topics and their items are walked in the order the curriculum declares them. In phase 1
the domain `Curriculum` contains only present items; the store owns the not-present flag.
Time is a parameter, and nothing here performs IO.
"""

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum

from dojo.domain.catalog import Curriculum, Item, Topic
from dojo.domain.ids import CurriculumId, ItemId, TopicId
from dojo.domain.learning import Card
from dojo.domain.schedule import due_cards, is_due

type ItemsByTopic = Mapping[TopicId, tuple[Item, ...]]


class ItemStatus(StrEnum):
    DONE = "done"
    DUE = "due"
    NEXT = "next"
    OPEN = "open"
    LOCKED = "locked"
    RETIRED = "retired"


@dataclass(frozen=True, slots=True)
class ItemProgress:
    item: Item
    status: ItemStatus


@dataclass(frozen=True, slots=True)
class TopicProgress:
    topic: Topic
    items: tuple[ItemProgress, ...]
    complete: bool
    unlocked: bool


@dataclass(frozen=True, slots=True)
class Progress:
    curriculum: CurriculumId
    topics: tuple[TopicProgress, ...]
    done: int
    total: int


@dataclass(frozen=True, slots=True)
class DailyPlan:
    due: tuple[Card, ...]
    next_item: Item | None


def next_item(curriculum: Curriculum, cards: Iterable[Card], now: datetime) -> Item | None:
    """The first item, in declaration order, of the first unlocked topic."""
    _require_aware(now)
    scheduled = _cards_by_item(curriculum, cards)
    items = _items_by_topic(curriculum)
    complete = _topic_completion(curriculum, items, scheduled)
    for topic in curriculum.topics:
        if not _unlocked(topic, complete):
            continue
        for item in items[topic.id]:
            if not item.retired and item.id not in scheduled:
                return item
    return None


def build_progress(curriculum: Curriculum, cards: Iterable[Card], now: datetime) -> Progress:
    """One status per item and one roll-up per topic, plus the done/total counts."""
    _require_aware(now)
    scheduled = _cards_by_item(curriculum, cards)
    items = _items_by_topic(curriculum)
    complete = _topic_completion(curriculum, items, scheduled)
    following = next_item(curriculum, scheduled.values(), now)
    rows: list[TopicProgress] = []
    done = total = 0
    for topic in curriculum.topics:
        unlocked = _unlocked(topic, complete)
        entries: list[ItemProgress] = []
        for item in items[topic.id]:
            card = scheduled.get(item.id)
            if item.retired:
                status = ItemStatus.RETIRED
            elif card is not None:
                status = ItemStatus.DUE if is_due(card, now) else ItemStatus.DONE
            elif following is not None and item.id == following.id:
                status = ItemStatus.NEXT
            elif unlocked:
                status = ItemStatus.OPEN
            else:
                status = ItemStatus.LOCKED
            if not item.retired:
                total += 1
                done += 1 if card is not None else 0
            entries.append(ItemProgress(item=item, status=status))
        rows.append(
            TopicProgress(
                topic=topic,
                items=tuple(entries),
                complete=complete[topic.id],
                unlocked=unlocked,
            )
        )
    return Progress(curriculum=curriculum.id, topics=tuple(rows), done=done, total=total)


def daily_plan(curriculum: Curriculum, cards: Iterable[Card], now: datetime) -> DailyPlan:
    """The due cards for servable items, earliest first, and the next item to start."""
    owned = tuple(card for card in cards if card.curriculum == curriculum.id)
    servable = {item.id for item in curriculum.items if not item.retired}
    return DailyPlan(
        due=tuple(due_cards((card for card in owned if card.item in servable), now)),
        next_item=next_item(curriculum, owned, now),
    )


def _items_by_topic(curriculum: Curriculum) -> ItemsByTopic:
    grouped: dict[TopicId, list[Item]] = {topic.id: [] for topic in curriculum.topics}
    for item in curriculum.items:
        if item.topic in grouped:
            grouped[item.topic].append(item)
    return {topic_id: tuple(items) for topic_id, items in grouped.items()}


def _cards_by_item(curriculum: Curriculum, cards: Iterable[Card]) -> Mapping[ItemId, Card]:
    return {card.item: card for card in cards if card.curriculum == curriculum.id}


def _topic_completion(
    curriculum: Curriculum, items: ItemsByTopic, scheduled: Mapping[ItemId, Card]
) -> Mapping[TopicId, bool]:
    return {
        topic.id: all(item.retired or item.id in scheduled for item in items[topic.id])
        for topic in curriculum.topics
    }


def _unlocked(topic: Topic, complete: Mapping[TopicId, bool]) -> bool:
    return all(complete.get(prereq, False) for prereq in topic.prereqs)


def _require_aware(now: datetime) -> None:
    if now.utcoffset() is None:
        raise ValueError("progress requires a timezone-aware now")

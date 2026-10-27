"""What to practise next: a due warm-up, then the next item, otherwise nothing.

A pure projection over the catalog, the cards and the clock. An active session is the
application's concern (`dojo.app.study`), not this module's; time is a parameter.
"""

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import datetime

from dojo.domain.catalog import Curriculum, Item
from dojo.domain.ids import AttemptKind
from dojo.domain.learning import Card
from dojo.domain.progress import daily_plan


@dataclass(frozen=True, slots=True)
class TaskChoice:
    item: Item
    kind: AttemptKind


def choose_task(curriculum: Curriculum, cards: Iterable[Card], now: datetime) -> TaskChoice | None:
    """The earliest due card is a warm-up; otherwise the next item is a solve.

    `daily_plan` has already filtered the due cards to present, non-retired items.
    """
    plan = daily_plan(curriculum, cards, now)
    for card in plan.due:
        item = _item(curriculum, card)
        if item is not None:
            return TaskChoice(item=item, kind=AttemptKind.WARMUP)
    if plan.next_item is not None:
        return TaskChoice(item=plan.next_item, kind=AttemptKind.SOLVE)
    return None


def _item(curriculum: Curriculum, card: Card) -> Item | None:
    return next((item for item in curriculum.items if item.id == card.item), None)

"""FSRS-4.5 scheduling as pure arithmetic.

No clock and no storage: `now` is always a parameter and a card is a value. A card is
created from its first review, with the grade seeding stability and difficulty; every
later review updates that state from the retrievability implied by the elapsed time.

All datetimes must be timezone-aware. A naive one is a programming error.
"""

import math
from collections.abc import Iterable
from datetime import datetime, timedelta

from dojo.domain.ids import CurriculumId, Grade, ItemId
from dojo.domain.learning import Card

#: FSRS forgetting curve: R(t, S) = (1 + FACTOR * t / S) ** DECAY.
FACTOR = 19 / 81
DECAY = -0.5

#: The retention an interval targets. At 0.9 the interval equals the stability.
TARGET_RETENTION = 0.9

#: FSRS-4.5's published default weights w0..w16. dojo does not re-tune them.
FSRS_W = (
    # w0-w3: initial stability, by grade
    0.4,
    0.6,
    2.4,
    5.8,
    # w4-w5: initial difficulty and its grade slope
    4.93,
    0.94,
    # w6-w7: difficulty update and its mean-reversion rate
    0.86,
    0.01,
    # w8-w10: successful-review stability growth
    1.49,
    0.14,
    0.94,
    # w11-w14: lapse stability
    2.18,
    0.05,
    0.34,
    1.26,
    # w15-w16: hard penalty and easy bonus
    0.29,
    2.61,
)

#: A deliberate product ceiling, not an FSRS default: no review waits over a year.
MAX_INTERVAL_DAYS = 365

_GRADES = (1, 2, 3, 4)


def new_card(curriculum: CurriculumId, item: ItemId, grade: Grade, now: datetime) -> Card:
    """Seed a card from the grade of its first review and schedule the next one."""
    _require_aware(now)
    _require_grade(grade)
    stability = FSRS_W[grade - 1]
    return Card(
        curriculum=curriculum,
        item=item,
        stability=stability,
        difficulty=_clamp_difficulty(FSRS_W[4] - (grade - 3) * FSRS_W[5]),
        reps=1,
        lapses=1 if grade == 1 else 0,
        due_at=now + timedelta(days=_interval_days(stability)),
        last_review_at=now,
        created_at=now,
    )


def review(card: Card, grade: Grade, now: datetime) -> Card:
    """Apply one FSRS-4.5 review at the retrievability elapsed time implies."""
    _require_aware(now, card.created_at, card.due_at)
    _require_grade(grade)
    anchor = card.last_review_at or card.created_at
    _require_aware(anchor)
    elapsed = max(0.0, (now - anchor).total_seconds() / 86400)
    retrievability = (1 + FACTOR * elapsed / card.stability) ** DECAY
    if grade == 1:
        failed = (
            FSRS_W[11]
            * card.difficulty ** -FSRS_W[12]
            * ((card.stability + 1) ** FSRS_W[13] - 1)
            * math.exp((1 - retrievability) * FSRS_W[14])
        )
        stability = max(0.1, min(card.stability, failed))
    else:
        stability = (
            card.stability
            * (
                1
                + math.exp(FSRS_W[8])
                * (11 - card.difficulty)
                * card.stability ** -FSRS_W[9]
                * (math.exp((1 - retrievability) * FSRS_W[10]) - 1)
            )
            * (FSRS_W[15] if grade == 2 else 1.0)
            * (FSRS_W[16] if grade == 4 else 1.0)
        )
    difficulty = _clamp_difficulty(
        FSRS_W[7] * FSRS_W[4] + (1 - FSRS_W[7]) * (card.difficulty - FSRS_W[6] * (grade - 3))
    )
    return Card(
        curriculum=card.curriculum,
        item=card.item,
        stability=stability,
        difficulty=difficulty,
        reps=card.reps + 1,
        lapses=card.lapses + (1 if grade == 1 else 0),
        due_at=now + timedelta(days=_interval_days(stability)),
        last_review_at=now,
        created_at=card.created_at,
    )


def is_due(card: Card, now: datetime) -> bool:
    """A card is due when its due moment has arrived."""
    _require_aware(now, card.due_at)
    return card.due_at <= now


def due_cards(cards: Iterable[Card], now: datetime) -> list[Card]:
    """The due cards, earliest first; ties break on item id for determinism."""
    _require_aware(now)
    due = [card for card in cards if is_due(card, now)]
    return sorted(due, key=lambda card: (card.due_at, card.item))


def _interval_days(stability: float) -> int:
    days = stability / FACTOR * (TARGET_RETENTION ** (1 / DECAY) - 1)
    return min(MAX_INTERVAL_DAYS, max(1, round(days)))


def _clamp_difficulty(value: float) -> float:
    return min(10.0, max(1.0, value))


def _require_grade(grade: Grade) -> None:
    if grade not in _GRADES:
        raise ValueError(f"grade must be 1-4, got {grade!r}")


def _require_aware(*values: datetime) -> None:
    if any(value.utcoffset() is None for value in values):
        raise ValueError("scheduling requires timezone-aware datetimes")

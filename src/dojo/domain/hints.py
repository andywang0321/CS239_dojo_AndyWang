"""The curriculum's hint ladder: what a tutor may reveal, and when it resets.

A policy is a value: the app reads the curriculum's TOML and decodes it, the domain
validates the mapping and applies the rules. Levels are ordered from least to most
revealing. Nothing here performs IO.
"""

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

type HintData = Mapping[str, Any]

_POLICY_KEYS = frozenset({"level", "reset_markers"})
_LEVEL_KEYS = frozenset({"name", "may"})


class HintPolicyError(ValueError):
    """A hint policy document is malformed."""


@dataclass(frozen=True, slots=True)
class HintLevel:
    name: str
    may: str


@dataclass(frozen=True, slots=True)
class HintPolicy:
    levels: tuple[HintLevel, ...]
    reset_markers: tuple[str, ...]

    @property
    def last(self) -> int:
        """The index of the most revealing level."""
        return len(self.levels) - 1

    def at(self, level: int) -> HintLevel:
        """The level at `level`, clamped so a stale session cannot point outside."""
        return self.levels[min(max(level, 0), self.last)]


DEFAULT_HINT_POLICY = HintPolicy(
    levels=(
        HintLevel(
            name="articulate",
            may=(
                "Ask what they have tried and where exactly they are stuck; "
                "do not name a technique."
            ),
        ),
        HintLevel(
            name="conceptual nudge",
            may="Name one property, constraint or invariant that matters; do not write code.",
        ),
        HintLevel(
            name="smallest step",
            may="Describe the next small step in words; never write code or the answer.",
        ),
    ),
    reset_markers=("stuck", "no idea", "i don't know", "lost"),
)


def parse_policy(data: HintData) -> HintPolicy:
    """Strictly parse a decoded `policies/hints.toml`; unknown keys and blank text fail."""
    _reject_unknown(data, _POLICY_KEYS, "hint policy")
    raw_levels = data.get("level")
    if not isinstance(raw_levels, list) or not raw_levels:
        raise HintPolicyError("hint policy needs at least one [[level]]")
    levels = tuple(_parse_level(item, index) for index, item in enumerate(raw_levels))
    raw_markers = data.get("reset_markers", [])
    if not isinstance(raw_markers, list):
        raise HintPolicyError("hint policy reset_markers must be a list")
    markers = tuple(_marker(value, index) for index, value in enumerate(raw_markers))
    return HintPolicy(levels=levels, reset_markers=markers)


def level_for(policy: HintPolicy, session_level: int, message: str) -> int:
    """The level to answer at: reset to 0 when the current message has a reset marker."""
    lowered = message.lower()
    if any(marker in lowered for marker in policy.reset_markers):
        return 0
    return _clamp(session_level, policy.last)


def advance(policy: HintPolicy, level: int, *, delivered: bool) -> int:
    """A delivered answer advances one level, capped; a withheld answer does not move."""
    if not delivered:
        return level
    return min(level + 1, policy.last)


def _parse_level(item: object, index: int) -> HintLevel:
    if not isinstance(item, Mapping):
        raise HintPolicyError(f"level[{index}] must be a table")
    _reject_unknown(item, _LEVEL_KEYS, f"level[{index}]")
    return HintLevel(
        name=_text(item.get("name"), f"level[{index}].name"),
        may=_text(item.get("may"), f"level[{index}].may"),
    )


def _text(value: object, locator: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise HintPolicyError(f"{locator} must be a non-empty string")
    return value.strip()


def _marker(value: object, index: int) -> str:
    if not isinstance(value, str) or not value.strip():
        raise HintPolicyError(f"reset_markers[{index}] must be a non-empty string")
    return value.strip().lower()


def _reject_unknown(data: Mapping[str, object], allowed: frozenset[str], label: str) -> None:
    unknown = sorted(set(data) - allowed)
    if unknown:
        expected = ", ".join(sorted(allowed))
        raise HintPolicyError(
            f"{label} has unknown key(s): {', '.join(unknown)}; expected {expected}"
        )


def _clamp(level: int, last: int) -> int:
    return min(max(level, 0), last)

"""The hint policy: strict parsing, the reset marker rule, and advancing."""

import tomllib

import pytest

from dojo.domain.hints import (
    DEFAULT_HINT_POLICY,
    HintPolicy,
    HintPolicyError,
    advance,
    level_for,
    parse_policy,
)

POLICY_TOML = """
reset_markers = ["stuck", "no idea"]

[[level]]
name = "articulate"
may = "Ask what they have tried."

[[level]]
name = "conceptual nudge"
may = "Name an invariant."

[[level]]
name = "smallest step"
may = "Name the next step."
"""


def policy() -> HintPolicy:
    return parse_policy(tomllib.loads(POLICY_TOML))


def test_parses_levels_in_least_to_most_revealing_order() -> None:
    parsed = policy()

    assert [level.name for level in parsed.levels] == [
        "articulate",
        "conceptual nudge",
        "smallest step",
    ]
    assert parsed.reset_markers == ("stuck", "no idea")
    assert parsed.last == 2
    assert parsed.at(1).may == "Name an invariant."


def test_level_index_is_clamped_to_the_policy() -> None:
    parsed = policy()

    assert parsed.at(-4).name == "articulate"
    assert parsed.at(99).name == "smallest step"
    assert level_for(parsed, -2, "hello") == 0
    assert level_for(parsed, 99, "hello") == 2


def test_a_reset_marker_in_the_current_message_uses_level_zero() -> None:
    parsed = policy()

    assert level_for(parsed, 2, "I am STUCK on this") == 0
    assert level_for(parsed, 1, "honestly, no idea") == 0
    assert level_for(parsed, 2, "I have tried upper()") == 2


def test_reset_markers_are_normalized_to_lowercase() -> None:
    parsed = parse_policy(
        {
            "level": [{"name": "nudge", "may": "Say a little."}],
            "reset_markers": ["  STUCK  "],
        }
    )

    assert parsed.reset_markers == ("stuck",)
    assert level_for(parsed, 0, "Stuck") == 0


def test_a_delivered_answer_advances_one_level_and_is_capped() -> None:
    parsed = policy()

    assert advance(parsed, 0, delivered=True) == 1
    assert advance(parsed, 1, delivered=True) == 2
    assert advance(parsed, 2, delivered=True) == 2


def test_a_withheld_answer_does_not_advance() -> None:
    parsed = policy()

    assert advance(parsed, 0, delivered=False) == 0
    assert advance(parsed, 2, delivered=False) == 2


def test_the_default_policy_is_a_generic_three_level_ladder() -> None:
    assert len(DEFAULT_HINT_POLICY.levels) == 3
    assert DEFAULT_HINT_POLICY.last == 2
    assert all(level.name and level.may for level in DEFAULT_HINT_POLICY.levels)
    assert DEFAULT_HINT_POLICY.reset_markers


@pytest.mark.parametrize(
    ("document", "message"),
    [
        ({}, "at least one"),
        ({"level": []}, "at least one"),
        ({"level": "not-a-list"}, "at least one"),
        ({"level": [{"name": "", "may": "x"}]}, "name must be a non-empty string"),
        ({"level": [{"name": "x", "may": " "}]}, "may must be a non-empty string"),
        ({"level": ["x"]}, "must be a table"),
        ({"level": [{"name": "x", "may": "y", "color": "red"}]}, "unknown key"),
        ({"level": [{"name": "x", "may": "y"}], "levels": []}, "unknown key"),
        ({"level": [{"name": "x", "may": "y"}], "reset_markers": "stuck"}, "must be a list"),
        ({"level": [{"name": "x", "may": "y"}], "reset_markers": [""]}, "non-empty string"),
        ({"level": [{"name": "x", "may": "y"}], "reset_markers": [3]}, "non-empty string"),
    ],
)
def test_malformed_policies_are_rejected(document: dict[str, object], message: str) -> None:
    with pytest.raises(HintPolicyError, match=message):
        parse_policy(document)

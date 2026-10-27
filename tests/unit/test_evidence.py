from datetime import UTC, datetime

import pytest

from dojo.domain.evidence import grade_from_evidence, strongest_assurance
from dojo.domain.ids import Assurance, EvaluatorId, Grade, Outcome
from dojo.domain.learning import Evidence

NOW = datetime(2026, 1, 1, 9, 0, tzinfo=UTC)


def _evidence(
    evaluator: EvaluatorId,
    outcome: Outcome,
    assurance: Assurance = Assurance.MACHINE,
) -> Evidence:
    return Evidence(
        evaluator=evaluator,
        assurance=assurance,
        outcome=outcome,
        score=None,
        summary="",
        details=None,
        produced_at=NOW,
    )


@pytest.mark.parametrize(
    ("outcome", "grade"),
    [(Outcome.PASS, 3), (Outcome.PARTIAL, 2), (Outcome.FAIL, 1)],
)
def test_a_required_outcome_maps_to_its_grade(outcome: Outcome, grade: Grade) -> None:
    assert grade_from_evidence([_evidence("visible", outcome)], ["visible"]) == grade


@pytest.mark.parametrize("outcome", [Outcome.ERROR, Outcome.UNRESOLVED])
def test_a_required_error_or_unresolved_leaves_the_grade_unresolved(
    outcome: Outcome,
) -> None:
    assert grade_from_evidence([_evidence("visible", outcome)], ["visible"]) is None


def test_a_missing_required_result_leaves_the_grade_unresolved() -> None:
    assert grade_from_evidence([], ["visible"]) is None
    assert grade_from_evidence([_evidence("style", Outcome.PASS)], ["visible"]) is None


def test_all_required_evidence_passing_is_a_three() -> None:
    evidence = [_evidence("visible", Outcome.PASS), _evidence("style", Outcome.PASS)]

    assert grade_from_evidence(evidence, ["visible", "style"]) == 3


def test_the_worst_required_outcome_decides() -> None:
    evidence = [
        _evidence("visible", Outcome.PASS),
        _evidence("style", Outcome.PARTIAL),
        _evidence("lint", Outcome.FAIL),
    ]

    assert grade_from_evidence(evidence, ["visible", "style", "lint"]) == 1
    assert grade_from_evidence(evidence, ["visible", "style"]) == 2


def test_an_unresolved_required_result_blocks_a_pass() -> None:
    evidence = [_evidence("visible", Outcome.PASS), _evidence("style", Outcome.ERROR)]
    also_unresolved = [
        _evidence("visible", Outcome.PASS),
        _evidence("style", Outcome.UNRESOLVED),
    ]

    assert grade_from_evidence(evidence, ["visible", "style"]) is None
    assert grade_from_evidence(also_unresolved, ["visible", "style"]) is None


def test_evidence_outside_the_required_set_does_not_grade() -> None:
    evidence = [_evidence("visible", Outcome.PASS), _evidence("reviewer", Outcome.FAIL)]

    assert grade_from_evidence(evidence, ["visible"]) == 3


@pytest.mark.parametrize(
    ("outcome", "grade"),
    [(Outcome.PASS, 3), (Outcome.PARTIAL, 2), (Outcome.FAIL, 1)],
)
def test_no_required_evaluators_uses_the_strongest_outcome(outcome: Outcome, grade: Grade) -> None:
    assert grade_from_evidence([_evidence("reviewer", outcome)], []) == grade


def test_no_required_evaluators_without_a_decisive_outcome_is_unresolved() -> None:
    assert grade_from_evidence([], []) is None
    assert grade_from_evidence([_evidence("reviewer", Outcome.ERROR)], []) is None


def test_no_required_evaluators_takes_the_strongest_decisive_outcome() -> None:
    evidence = [
        _evidence("reviewer", Outcome.FAIL),
        _evidence("style", Outcome.ERROR),
        _evidence("visible", Outcome.PARTIAL),
    ]

    assert grade_from_evidence(evidence, []) == 2
    assert grade_from_evidence([*evidence, _evidence("mentor", Outcome.PASS)], []) == 3


def test_the_default_policy_never_awards_a_four() -> None:
    for outcome in Outcome:
        assert grade_from_evidence([_evidence("visible", outcome)], ["visible"]) != 4


def test_strongest_assurance_ranks_machine_first() -> None:
    evidence = [
        _evidence("self", Outcome.PASS, Assurance.SELF),
        _evidence("judged", Outcome.PASS, Assurance.JUDGED),
        _evidence("measured", Outcome.PASS, Assurance.MEASURED),
        _evidence("machine", Outcome.PASS, Assurance.MACHINE),
    ]

    assert strongest_assurance(evidence) == Assurance.MACHINE


def test_strongest_assurance_without_evidence_is_none() -> None:
    assert strongest_assurance([]) is None
    assert strongest_assurance([_evidence("self", Outcome.PASS, Assurance.SELF)]) == (
        Assurance.SELF
    )

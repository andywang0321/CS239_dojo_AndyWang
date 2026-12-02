"""Tests for the deterministic review body."""

from a2a_reviewer.review import review
from tests.support import evidence, make_request


def test_pass_evidence_becomes_strengths_and_names_the_grade() -> None:
    result = review(make_request(grade=3, evidence_items=[evidence()]))

    assert "grade 3 (pass)" in result.summary
    assert "shout" in result.summary
    assert "example" in result.summary
    assert "1 of 1 evaluator report" in result.summary
    assert len(result.strengths) == 1
    assert "tests" in result.strengths[0]
    assert "machine assurance" in result.strengths[0]
    assert result.improvements == ()
    assert result.quality == 0.8
    assert result.next_steps


def test_fail_evidence_becomes_improvements_and_next_steps() -> None:
    failing = evidence(outcome="fail", summary="3/5 cases passed")
    result = review(make_request(grade=1, evidence_items=[failing]))

    assert "grade 1 (fail)" in result.summary
    assert result.strengths == ()
    assert len(result.improvements) == 1
    assert "tests" in result.improvements[0]
    assert "fail" in result.improvements[0]
    assert "3/5" in result.improvements[0]
    assert any("tests" in step for step in result.next_steps)
    assert result.quality == 0.2


def test_unresolved_evidence_is_ungraded_and_has_no_quality() -> None:
    unresolved = evidence(outcome="unresolved", summary="the check timed out")
    result = review(make_request(grade=None, evidence_items=[unresolved]))

    assert "ungraded" in result.summary
    assert result.strengths == ()
    assert any("unresolved" in item for item in result.improvements)
    assert any("timed out" in step for step in result.next_steps)
    assert result.quality is None


def test_mixed_evidence_reports_both_sides() -> None:
    visible = evidence(evaluator="visible", outcome="pass", summary="3/3 examples")
    private = evidence(evaluator="tests", outcome="partial", summary="2/5 cases")
    result = review(make_request(grade=2, evidence_items=[visible, private]))

    assert "grade 2 (partial)" in result.summary
    assert "1 of 2 evaluator reports passed" in result.summary
    assert len(result.strengths) == 1
    assert "visible" in result.strengths[0]
    assert len(result.improvements) == 1
    assert "tests" in result.improvements[0]
    assert result.quality == 0.5


def test_no_evidence_is_reported_honestly() -> None:
    result = review(make_request(grade=3, evidence_items=[]))

    assert "no evaluator evidence was recorded" in result.summary
    assert result.strengths == ()
    assert result.improvements == ()
    assert any("evaluator" in step for step in result.next_steps)


def test_review_is_deterministic() -> None:
    first = review(make_request(grade=2, evidence_items=[evidence(outcome="partial")]))
    second = review(make_request(grade=2, evidence_items=[evidence(outcome="partial")]))

    assert first == second


def test_quality_is_derived_from_every_grade() -> None:
    expected = {1: 0.2, 2: 0.5, 3: 0.8, 4: 1.0}
    for grade, quality in expected.items():
        result = review(make_request(grade=grade))
        assert result.quality is not None
        assert result.quality == quality
        assert 0.0 <= result.quality <= 1.0

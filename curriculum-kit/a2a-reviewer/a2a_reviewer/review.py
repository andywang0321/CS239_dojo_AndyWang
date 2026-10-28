"""The deterministic reference review: evidence and grade in, advice out.

It is deliberately not a model. It reports what each evaluator said, names the grade the
engine recorded and turns that grade into an advisory quality value. It never invents a
finding, awards a grade or claims correctness on its own.
"""

from collections.abc import Sequence

from a2a_reviewer.contracts import OutcomeName, ReviewEvidence, ReviewRequest, ReviewResult

_GRADE_LABELS = {1: "fail", 2: "partial", 3: "pass", 4: "distinction"}
_QUALITY_BY_GRADE = {1: 0.2, 2: 0.5, 3: 0.8, 4: 1.0}
_OUTCOME_ADVICE: dict[OutcomeName, str] = {
    "fail": "fix the failing behaviour and resubmit",
    "partial": "finish the partial cases and resubmit",
    "error": "rerun the evaluator; an errored result leaves the submission ungraded",
    "unresolved": "resolve the open check; an unresolved result leaves the submission ungraded",
}


def review(request: ReviewRequest) -> ReviewResult:
    """Compute one deterministic, advisory result for a valid request."""
    passed = tuple(item for item in request.evidence if item.outcome == "pass")
    not_passed = tuple(item for item in request.evidence if item.outcome != "pass")
    return ReviewResult(
        summary=_summary(request, passed),
        strengths=tuple(_strength(item) for item in passed),
        improvements=_improvements(request, not_passed),
        next_steps=_next_steps(request, not_passed),
        quality=_quality(request.grade),
    )


def _summary(request: ReviewRequest, passed: Sequence[ReviewEvidence]) -> str:
    if request.grade is None:
        verdict = "ungraded"
    else:
        verdict = f"grade {request.grade} ({_GRADE_LABELS[request.grade]})"
    if request.evidence:
        evidence = f"{len(passed)} of {len(request.evidence)} evaluator reports passed"
    else:
        evidence = "no evaluator evidence was recorded"
    return f"Review of {request.item} in {request.curriculum}: {verdict}; {evidence}."


def _strength(item: ReviewEvidence) -> str:
    detail = f": {item.summary}" if item.summary else ""
    return f"{item.evaluator} passed with {item.assurance} assurance{detail}"


def _improvements(request: ReviewRequest, not_passed: Sequence[ReviewEvidence]) -> tuple[str, ...]:
    improvements = tuple(_improvement(item) for item in not_passed)
    if request.grade is None:
        improvements += (
            "The submission is ungraded: a required evaluator is missing or reported "
            "error/unresolved.",
        )
    return improvements


def _improvement(item: ReviewEvidence) -> str:
    detail = f" ({item.summary})" if item.summary else ""
    return f"{item.evaluator} reported {item.outcome}{detail}; {_OUTCOME_ADVICE[item.outcome]}."


def _next_steps(request: ReviewRequest, not_passed: Sequence[ReviewEvidence]) -> tuple[str, ...]:
    steps = tuple(_address(item) for item in not_passed)
    if not request.evidence:
        steps += ("Run the item's evaluators before resubmitting; there is nothing to review.",)
    elif request.grade is None:
        steps += ("Resubmit once every required evaluator reports pass, partial or fail.",)
    elif request.grade >= 3:
        steps += ("Move on to the next item; the recorded grade stands.",)
    else:
        steps += ("Resubmit after fixing the reported issues; the recorded grade stands.",)
    return steps


def _address(item: ReviewEvidence) -> str:
    problem = item.summary or f"the {item.outcome} result"
    return f"Address {item.evaluator}: {problem}."


def _quality(grade: int | None) -> float | None:
    return None if grade is None else _QUALITY_BY_GRADE[grade]

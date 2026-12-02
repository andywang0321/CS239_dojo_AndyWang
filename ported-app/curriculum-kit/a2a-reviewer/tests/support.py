"""Shared review.v1 fixtures for the agent's tests."""

from collections.abc import Sequence

from a2a_reviewer.contracts import OutcomeName, ReviewEvidence, ReviewRequest, SubmissionFile


def evidence(
    evaluator: str = "tests",
    outcome: OutcomeName = "pass",
    summary: str = "5/5 cases passed",
    assurance: str = "machine",
) -> ReviewEvidence:
    """Build one evaluator report."""
    return ReviewEvidence(
        evaluator=evaluator,
        assurance=assurance,
        outcome=outcome,
        summary=summary,
    )


def make_request(
    *,
    grade: int | None = 3,
    evidence_items: Sequence[ReviewEvidence] | None = None,
) -> ReviewRequest:
    """Build the example curriculum's review request, varied by the caller."""
    items = (evidence(),) if evidence_items is None else tuple(evidence_items)
    return ReviewRequest(
        curriculum="example",
        item="shout",
        statement="Shout a string: return it uppercased with a trailing exclamation mark.",
        files=(SubmissionFile(path="solution.py", content="def shout(text): ..."),),
        evidence=items,
        grade=grade,
        claims={"approach": "upper plus punctuation"},
    )

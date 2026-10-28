"""The versioned wire contracts between dojo and a curriculum's evaluator tools.

`assessment.v1` is one MCP tool call: the request is a submission snapshot, the result is
one verdict. The *assurance* of the evidence is declared by the curriculum manifest, not
by the result, so a tool cannot upgrade its own evidence.

The JSON shape is the contract; these models are its executable form on both sides.
"""

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

type OutcomeName = Literal["pass", "fail", "partial", "error", "unresolved"]


class ContractModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class SubmissionFile(ContractModel):
    path: str = Field(min_length=1)
    content: str


class AssessmentRequest(ContractModel):
    contract: Literal["assessment.v1"] = "assessment.v1"
    curriculum: str = Field(min_length=1)
    item: str = Field(min_length=1)
    files: tuple[SubmissionFile, ...]
    claims: dict[str, str] = Field(default_factory=dict)


class AssessmentResult(ContractModel):
    contract: Literal["assessment.v1"] = "assessment.v1"
    outcome: OutcomeName
    score: float | None = Field(default=None, ge=0.0, le=1.0)
    summary: str
    details: dict[str, Any] = Field(default_factory=dict)


class ReviewEvidence(ContractModel):
    evaluator: str = Field(min_length=1)
    assurance: str = Field(min_length=1)
    outcome: OutcomeName
    summary: str


class ReviewRequest(ContractModel):
    """The engine -> A2A reviewer request. Only the review view, never hidden material."""

    contract: Literal["review.v1"] = "review.v1"
    curriculum: str = Field(min_length=1)
    item: str = Field(min_length=1)
    statement: str
    files: tuple[SubmissionFile, ...]
    evidence: tuple[ReviewEvidence, ...]
    grade: int | None = Field(default=None, ge=1, le=4)
    claims: dict[str, str] = Field(default_factory=dict)


class ReviewResult(ContractModel):
    """The post-solve reviewer's advice. Advisory: it never changes a grade."""

    summary: str
    strengths: tuple[str, ...] = ()
    improvements: tuple[str, ...] = ()
    next_steps: tuple[str, ...] = ()
    quality: float | None = Field(default=None, ge=0.0, le=1.0)


class AuditResult(ContractModel):
    """The leak auditor's verdict on a candidate tutor answer."""

    verdict: Literal["allow", "revise", "block"]
    reason: str = ""
    revised: str | None = None

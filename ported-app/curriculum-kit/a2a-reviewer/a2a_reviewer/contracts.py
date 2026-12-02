"""The wire contracts the reviewer speaks.

These are a local mirror of `dojo.protocol.contracts.ReviewRequest` and
`ReviewResult`; the project must not depend on the engine. The JSON shape is the
contract, the models are its executable form on the agent's side of the wire.
"""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

type OutcomeName = Literal["pass", "fail", "partial", "error", "unresolved"]


class ContractModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class SubmissionFile(ContractModel):
    path: str = Field(min_length=1)
    content: str


class ReviewEvidence(ContractModel):
    evaluator: str = Field(min_length=1)
    assurance: str = Field(min_length=1)
    outcome: OutcomeName
    summary: str


class ReviewRequest(ContractModel):
    """The engine -> reviewer request: the review view and nothing hidden."""

    contract: Literal["review.v1"] = "review.v1"
    curriculum: str = Field(min_length=1)
    item: str = Field(min_length=1)
    statement: str
    files: tuple[SubmissionFile, ...]
    evidence: tuple[ReviewEvidence, ...]
    grade: int | None = Field(default=None, ge=1, le=4)
    claims: dict[str, str] = Field(default_factory=dict)


class ReviewResult(ContractModel):
    """The reviewer's advice. Advisory: it never changes a grade."""

    summary: str
    strengths: tuple[str, ...] = ()
    improvements: tuple[str, ...] = ()
    next_steps: tuple[str, ...] = ()
    quality: float | None = Field(default=None, ge=0.0, le=1.0)

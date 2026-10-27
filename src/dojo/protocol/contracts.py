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

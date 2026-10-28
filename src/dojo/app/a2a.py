"""The A2A ports: discover an agent's skills and ask it for a review.

The SDK lives in `dojo.adapters.a2a`; this module is the boundary the use cases speak.
Discovery and review fail as values, so enrollment refuses and a session degrades
instead of crashing.
"""

from dataclasses import dataclass
from typing import Protocol

from dojo.app.ai.context import ReviewerView
from dojo.domain.catalog import Agent, Curriculum
from dojo.protocol.contracts import (
    ReviewEvidence,
    ReviewRequest,
    ReviewResult,
    SubmissionFile,
)


@dataclass(frozen=True, slots=True)
class A2AReviewOutcome:
    """A parsed review with its provenance, or a typed failure."""

    result: ReviewResult | None
    error: str | None
    latency_ms: int
    prompt_sha256: str | None
    agent: str
    skill: str


class A2AReviewer(Protocol):
    def skills(self, agent: Agent) -> frozenset[str]: ...

    def review(self, agent: Agent, skill: str, request: ReviewRequest) -> A2AReviewOutcome: ...


class AgentProbe(Protocol):
    def skills(self, agent: Agent) -> frozenset[str]: ...


class A2AUnavailable(Exception):
    """An agent card, skill or review could not be obtained."""


def review_request(curriculum: str, item: str, view: ReviewerView) -> ReviewRequest:
    """The request carries exactly the review view: never hidden tests or a reference."""
    return ReviewRequest(
        curriculum=curriculum,
        item=item,
        statement=view.statement,
        files=tuple(SubmissionFile(path=file.path, content=file.content) for file in view.files),
        evidence=tuple(
            ReviewEvidence(
                evaluator=entry.evaluator,
                assurance=entry.assurance.value,
                outcome=entry.outcome.value,
                summary=entry.summary,
            )
            for entry in view.evidence
        ),
        grade=view.grade,
        claims=dict(view.claims),
    )


def verify_capabilities(curriculum: Curriculum, probe: AgentProbe) -> str | None:
    """Check every `a2a` capability's card and skill; return the first problem, if any."""
    cards: dict[str, frozenset[str]] = {}
    for name, capability in curriculum.capabilities.items():
        if capability.impl != "a2a":
            continue
        agent = curriculum.agents.get(capability.agent or "")
        if agent is None or capability.skill is None:
            return f"capability {name!r} does not name a declared agent and skill"
        if agent.id not in cards:
            try:
                cards[agent.id] = probe.skills(agent)
            except Exception as exc:  # an unreachable card is an enrollment failure
                return f"cannot verify A2A agent {agent.id!r}: {_reason(exc)}"
        if capability.skill not in cards[agent.id]:
            available = ", ".join(sorted(cards[agent.id])) or "none"
            return (
                f"A2A agent {agent.id!r} does not expose skill {capability.skill!r} "
                f"(available: {available})"
            )
    return None


def _reason(error: Exception) -> str:
    return str(error) or type(error).__name__

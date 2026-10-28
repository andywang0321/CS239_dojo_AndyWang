"""The A2A ports and adapter: the review view, the card probe and typed failures."""

import hashlib
import json
import subprocess
import sys
from collections.abc import AsyncIterator
from dataclasses import dataclass, field
from pathlib import Path

import pytest
from a2a.helpers import new_text_artifact, new_text_message
from a2a.types import (
    AgentCard,
    AgentSkill,
    Role,
    SendMessageRequest,
    StreamResponse,
    Task,
    TaskState,
    TaskStatus,
)

from dojo.adapters import a2a as a2a_adapter
from dojo.adapters.a2a import A2AClientAdapter
from dojo.app.a2a import A2AReviewOutcome, A2AUnavailable, review_request, verify_capabilities
from dojo.app.ai.context import ReviewerView
from dojo.domain.catalog import Agent, Capability, Curriculum, Display
from dojo.domain.ids import Assurance, Outcome
from dojo.domain.learning import Evidence
from dojo.protocol.contracts import ReviewEvidence, ReviewRequest
from dojo.protocol.contracts import SubmissionFile as ContractFile
from unit.ai_doubles import FILES, NOW, STATEMENT

AGENT = Agent(id="reviewer", url="http://127.0.0.1:8765/")
REVIEW = {
    "summary": "A clear solution.",
    "strengths": ["readable"],
    "improvements": ["name the helper"],
    "next_steps": ["try a set for dedupe"],
    "quality": 0.75,
}
REQUEST = ReviewRequest(
    curriculum="example",
    item="shout",
    statement=STATEMENT,
    files=(
        ContractFile(path="solution.py", content="def shout(word):\n    return word.upper()\n"),
    ),
    evidence=(
        ReviewEvidence(evaluator="tests", assurance="machine", outcome="pass", summary="5/5 cases"),
    ),
    grade=3,
    claims={"time": "linear"},
)
PAYLOAD = REQUEST.model_dump_json()
REPLY = json.dumps(REVIEW)
CARD = AgentCard(skills=[AgentSkill(id="review", name="Review", description="Review it.")])
VIEW = ReviewerView(
    statement=STATEMENT,
    files=FILES,
    evidence=(
        Evidence(
            evaluator="tests",
            assurance=Assurance.MACHINE,
            outcome=Outcome.PASS,
            score=1.0,
            summary="5/5 cases",
            details={},
            produced_at=NOW,
        ),
    ),
    grade=3,
    claims={"edge cases": "considered"},
)


@dataclass
class FakeProbe:
    skills_result: frozenset[str] = frozenset({"review"})
    error: Exception | None = None
    calls: list[str] = field(default_factory=list)

    def skills(self, agent: Agent) -> frozenset[str]:
        self.calls.append(agent.id)
        if self.error is not None:
            raise self.error
        return self.skills_result


def _curriculum(
    capabilities: dict[str, Capability], agents: dict[str, Agent] | None = None
) -> Curriculum:
    return Curriculum(
        id="example",
        title="Example",
        version="0.1.0",
        source="local",
        license="CC0-1.0",
        root=Path("/nonexistent"),
        manifest_hash="0" * 64,
        topics=(),
        items=(),
        evaluators=(),
        display=Display(topic="Module", item="Exercise", outline="Path"),
        server=None,
        capabilities=capabilities,
        contracts=(),
        agents=agents or {"reviewer": AGENT},
    )


def test_the_review_request_carries_only_the_review_view() -> None:
    request = review_request("example", "shout", VIEW)

    assert request.contract == "review.v1"
    assert request.curriculum == "example"
    assert request.item == "shout"
    assert request.statement == STATEMENT
    assert [(file.path, file.content) for file in request.files] == [
        (file.path, file.content) for file in FILES
    ]
    assert request.evidence == (
        ReviewEvidence(evaluator="tests", assurance="machine", outcome="pass", summary="5/5 cases"),
    )
    assert request.grade == 3
    assert request.claims == {"edge cases": "considered"}
    assert "hidden" not in request.model_dump_json()


def test_a_declared_skill_verifies_the_agent_card() -> None:
    probe = FakeProbe()
    curriculum = _curriculum({"review": Capability(impl="a2a", agent="reviewer", skill="review")})

    assert verify_capabilities(curriculum, probe) is None
    assert probe.calls == ["reviewer"]


def test_one_card_is_fetched_once_for_several_capabilities() -> None:
    probe = FakeProbe()
    curriculum = _curriculum(
        {
            "review": Capability(impl="a2a", agent="reviewer", skill="review"),
            "audit": Capability(impl="a2a", agent="reviewer", skill="review"),
        }
    )

    assert verify_capabilities(curriculum, probe) is None
    assert probe.calls == ["reviewer"]


def test_a_missing_skill_names_the_available_ones() -> None:
    probe = FakeProbe(skills_result=frozenset({"teach", "other"}))

    problem = verify_capabilities(
        _curriculum({"review": Capability(impl="a2a", agent="reviewer", skill="review")}), probe
    )

    assert problem is not None
    assert "does not expose skill 'review'" in problem
    assert "(available: other, teach)" in problem


def test_an_unreachable_card_is_a_typed_failure() -> None:
    probe = FakeProbe(error=RuntimeError("connection refused"))

    problem = verify_capabilities(
        _curriculum({"review": Capability(impl="a2a", agent="reviewer", skill="review")}), probe
    )

    assert problem == "cannot verify A2A agent 'reviewer': connection refused"


def test_a_capability_with_an_unknown_agent_or_no_skill_fails() -> None:
    agent = Capability(impl="a2a", agent="ghost", skill="review")
    skill = Capability(impl="a2a", agent="reviewer")

    assert verify_capabilities(_curriculum({"review": agent}), FakeProbe()) == (
        "capability 'review' does not name a declared agent and skill"
    )
    assert verify_capabilities(_curriculum({"review": skill}), FakeProbe()) == (
        "capability 'review' does not name a declared agent and skill"
    )


def test_non_a2a_capabilities_never_probe() -> None:
    probe = FakeProbe()
    curriculum = _curriculum(
        {
            "review": Capability(impl="llm", prompt="prompts/reviewer.md"),
            "variant": Capability(impl="mcp", tool="variant.make"),
        }
    )

    assert verify_capabilities(curriculum, probe) is None
    assert probe.calls == []


def test_skills_returns_the_card_skill_ids(monkeypatch: pytest.MonkeyPatch) -> None:
    _wire(monkeypatch, AgentCard(skills=[AgentSkill(id="review"), AgentSkill(id="teach")]))

    assert A2AClientAdapter().skills(AGENT) == frozenset({"review", "teach"})


def test_an_unreachable_card_raises_a_typed_failure(monkeypatch: pytest.MonkeyPatch) -> None:
    class BrokenResolver:
        def __init__(self, http: object, base_url: str) -> None:
            self.base_url = base_url

        async def get_agent_card(self) -> AgentCard:
            raise RuntimeError("connection refused")

    monkeypatch.setattr(a2a_adapter, "A2ACardResolver", BrokenResolver)

    with pytest.raises(A2AUnavailable, match="connection refused"):
        A2AClientAdapter().skills(AGENT)


def test_a_review_is_one_json_text_part_and_records_provenance(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    client = _wire(monkeypatch, CARD, _response(REPLY))

    outcome = A2AClientAdapter().review(AGENT, "review", REQUEST)

    assert outcome.error is None
    assert outcome.result is not None
    assert outcome.result.summary == "A clear solution."
    assert outcome.result.quality == 0.75
    assert outcome.agent == "reviewer"
    assert outcome.skill == "review"
    assert outcome.prompt_sha256 == hashlib.sha256(PAYLOAD.encode("utf-8")).hexdigest()
    assert outcome.latency_ms >= 0
    [sent] = client.requests
    assert sent.message.role == Role.ROLE_USER
    assert sent.message.parts[0].text == PAYLOAD
    assert sent.message.parts[0].media_type == "application/json"


def test_a_task_artifact_is_read_with_the_sdk_helpers(monkeypatch: pytest.MonkeyPatch) -> None:
    artifact = new_text_artifact("review", REPLY)
    chunk = StreamResponse(
        task=Task(
            status=TaskStatus(state=TaskState.TASK_STATE_COMPLETED),
            artifacts=[artifact],
        )
    )
    _wire(monkeypatch, CARD, chunk)

    outcome = A2AClientAdapter().review(AGENT, "review", REQUEST)

    assert outcome.result is not None
    assert outcome.result.summary == "A clear solution."


def test_a_failed_or_unfinished_task_is_an_error(monkeypatch: pytest.MonkeyPatch) -> None:
    failed = StreamResponse(task=Task(status=TaskStatus(state=TaskState.TASK_STATE_FAILED)))
    working = StreamResponse(task=Task(status=TaskStatus(state=TaskState.TASK_STATE_WORKING)))

    failed_outcome = _review_with(monkeypatch, failed)
    working_outcome = _review_with(monkeypatch, working)

    assert failed_outcome.result is None
    assert failed_outcome.error == "the A2A task ended in state failed"
    assert working_outcome.result is None
    assert working_outcome.error == "the A2A task did not complete"


def test_a_missing_skill_never_sends_the_request(monkeypatch: pytest.MonkeyPatch) -> None:
    client = _wire(monkeypatch, AgentCard(skills=[AgentSkill(id="other")]), _response(REPLY))

    outcome = A2AClientAdapter().review(AGENT, "review", REQUEST)

    assert outcome.result is None
    assert outcome.error is not None
    assert "does not expose skill 'review'" in outcome.error
    assert client.requests == []


def test_no_text_and_invalid_json_are_errors(monkeypatch: pytest.MonkeyPatch) -> None:
    empty = _review_with(monkeypatch, StreamResponse())
    invalid = _review_with(monkeypatch, StreamResponse(message=new_text_message("not JSON")))

    assert empty.error == "the A2A agent returned no text"
    assert invalid.result is None
    assert invalid.error is not None
    assert "invalid review JSON" in invalid.error


def test_a_transport_error_is_an_outcome_not_a_crash(monkeypatch: pytest.MonkeyPatch) -> None:
    client = FakeClient(error=RuntimeError("connection reset"))
    _wire_client(monkeypatch, CARD, client)

    outcome = A2AClientAdapter().review(AGENT, "review", REQUEST)

    assert outcome.result is None
    assert outcome.error is not None
    assert "connection reset" in outcome.error


def test_importing_the_cli_does_not_import_the_a2a_sdk() -> None:
    script = (
        "import sys\n"
        "import dojo.runtime.cli\n"
        "assert not any(n == 'a2a' or n.startswith('a2a.') for n in sys.modules)\n"
        "assert 'google.protobuf' not in sys.modules\n"
    )

    result = subprocess.run([sys.executable, "-c", script], capture_output=True, text=True)

    assert result.returncode == 0, result.stderr


@dataclass
class FakeClient:
    chunks: tuple[StreamResponse, ...] = ()
    error: Exception | None = None
    requests: list[SendMessageRequest] = field(default_factory=list)

    async def send_message(self, request: SendMessageRequest) -> AsyncIterator[StreamResponse]:
        self.requests.append(request)
        if self.error is not None:
            raise self.error
        for chunk in self.chunks:
            yield chunk


def _response(text: str) -> StreamResponse:
    return StreamResponse(message=new_text_message(text, role=Role.ROLE_AGENT))


def _wire(monkeypatch: pytest.MonkeyPatch, card: AgentCard, *chunks: StreamResponse) -> FakeClient:
    client = FakeClient(chunks=tuple(chunks))
    _wire_client(monkeypatch, card, client)
    return client


def _wire_client(monkeypatch: pytest.MonkeyPatch, card: AgentCard, client: FakeClient) -> None:
    class FakeResolver:
        def __init__(self, http: object, base_url: str) -> None:
            self.base_url = base_url

        async def get_agent_card(self) -> AgentCard:
            return card

    async def fake_create(card: AgentCard, config: object) -> FakeClient:
        return client

    monkeypatch.setattr(a2a_adapter, "A2ACardResolver", FakeResolver)
    monkeypatch.setattr(a2a_adapter, "create_client", fake_create)


def _review_with(monkeypatch: pytest.MonkeyPatch, *chunks: StreamResponse) -> A2AReviewOutcome:
    _wire(monkeypatch, CARD, *chunks)
    return A2AClientAdapter().review(AGENT, "review", REQUEST)

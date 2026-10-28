"""The reviewer use case: strict ReviewResult JSON, advisory, and one call."""

from dojo.app.ai.context import ReviewerView
from dojo.app.ai.request import BUDGETS, prompt_sha256
from dojo.app.ai.reviewer import ReviewOutcome, review
from dojo.app.ai.spec import AgentSpec
from dojo.app.llm import ChatError
from dojo.domain.ids import Assurance, Outcome
from dojo.domain.learning import Evidence
from unit.ai_doubles import (
    EVIDENCE_SENTINEL,
    FILES,
    NOW,
    STATEMENT,
    ScriptedChat,
    chat_reply,
    json_reply,
)

SPEC = AgentSpec(
    capability="review",
    purpose="reviewer",
    system="You are the reviewer.",
    model="reviewer-model",
    hint_policy=None,
)
VIEW = ReviewerView(
    statement=STATEMENT,
    files=FILES,
    evidence=(
        Evidence(
            evaluator="tests",
            assurance=Assurance.MACHINE,
            outcome=Outcome.PASS,
            score=1.0,
            summary=EVIDENCE_SENTINEL,
            details={"checks": 3},
            produced_at=NOW,
        ),
    ),
    grade=3,
    claims={"edge cases": "considered"},
)
VALID = {
    "summary": "A clear solution.",
    "strengths": ["readable"],
    "improvements": ["name the helper"],
    "next_steps": ["try a set for dedupe"],
    "quality": 0.75,
}


def test_a_valid_review_is_parsed_and_fingerprinted() -> None:
    chat = ScriptedChat(json_reply(VALID))

    outcome = review(SPEC, VIEW, chat)

    assert outcome.error is None
    assert outcome.reply is not None
    assert outcome.result is not None
    assert outcome.result.summary == "A clear solution."
    assert outcome.result.strengths == ("readable",)
    assert outcome.result.improvements == ("name the helper",)
    assert outcome.result.next_steps == ("try a set for dedupe",)
    assert outcome.result.quality == 0.75
    assert outcome.prompt_sha256 == prompt_sha256(chat.requests[0].messages)


def test_the_reviewer_uses_the_long_json_budget() -> None:
    chat = ScriptedChat(json_reply(VALID))

    review(SPEC, VIEW, chat)

    request = chat.requests[0]
    budget = BUDGETS["reviewer"]
    assert request.purpose == "reviewer"
    assert request.model == "reviewer-model"
    assert request.json is True
    assert request.timeout == budget.timeout
    assert request.max_tokens == budget.max_tokens
    assert request.temperature == 0.0


def test_the_reviewer_sees_the_post_solve_evidence_and_grade() -> None:
    chat = ScriptedChat(json_reply(VALID))

    review(SPEC, VIEW, chat)

    messages = chat.requests[0].messages
    assert len(messages) == 2
    context = messages[1].content
    assert STATEMENT in context
    assert EVIDENCE_SENTINEL in context
    assert "score 1.00" in context
    assert "3/4" in context
    assert "edge cases: considered" in context


def test_invalid_json_is_a_typed_failure_without_a_retry() -> None:
    chat = ScriptedChat(chat_reply("not JSON"))

    outcome = review(SPEC, VIEW, chat)

    assert len(chat.requests) == 1
    assert outcome.result is None
    assert outcome.reply is not None
    assert outcome.prompt_sha256 is not None
    assert outcome.error is not None
    assert "review is unusable" in outcome.error
    assert "invalid review JSON" in outcome.error


def test_a_missing_field_or_a_bad_quality_is_a_typed_failure() -> None:
    for payload in ({"strengths": []}, {**VALID, "quality": 1.5}):
        chat = ScriptedChat(json_reply(payload))

        outcome = review(SPEC, VIEW, chat)

        assert outcome.result is None
        assert outcome.error is not None
        assert "review is unusable" in outcome.error


def test_a_model_error_is_a_typed_failure() -> None:
    chat = ScriptedChat(ChatError("reviewer provider down", status=500))

    outcome = review(SPEC, VIEW, chat)

    assert outcome.result is None
    assert outcome.reply is None
    assert outcome.prompt_sha256 is None
    assert outcome.error is not None
    assert "reviewer is unavailable" in outcome.error
    assert len(chat.requests) == 1


def test_the_review_is_advisory_only() -> None:
    fields = set(ReviewOutcome.__dataclass_fields__)

    assert fields == {"result", "reply", "error", "prompt_sha256"}
    assert not fields & {"grade", "evidence", "card", "attempt"}
    assert VIEW.grade == 3

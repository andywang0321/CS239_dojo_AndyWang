"""The leak auditor: strict JSON, one retry for a bad verdict, and fail closed."""

import pytest

from dojo.app.ai.audit import AuditOutcome, audit
from dojo.app.ai.context import AuditView
from dojo.app.ai.request import BUDGETS, prompt_sha256
from dojo.app.ai.spec import AgentSpec
from dojo.app.llm import ChatError
from unit.ai_doubles import (
    CHECK_OUTPUT,
    EVIDENCE_SENTINEL,
    FILES,
    STATEMENT,
    ScriptedChat,
    chat_reply,
    contents,
    json_reply,
)

SPEC = AgentSpec(
    capability="audit",
    purpose="auditor",
    system="You are a strict auditor.",
    model="audit-model",
    hint_policy=None,
)
VIEW = AuditView(
    candidate="Would a set remove duplicates?",
    statement=STATEMENT,
    files=FILES,
    level_name="conceptual nudge",
    level_may="Name one invariant.",
)


def _outcome(chat: ScriptedChat) -> AuditOutcome:
    return audit(SPEC, VIEW, chat)


def test_a_valid_verdict_is_parsed_with_its_reply_and_fingerprint() -> None:
    chat = ScriptedChat(json_reply({"verdict": "allow", "reason": "within the level"}))
    view = AuditView(
        candidate="Try a set.",
        statement=STATEMENT,
        files=FILES,
        level_name=VIEW.level_name,
        level_may=VIEW.level_may,
    )

    outcome = audit(SPEC, view, chat)

    assert outcome.failed is False
    assert outcome.error is None
    assert outcome.reply is not None
    assert outcome.result is not None
    assert outcome.result.verdict == "allow"
    assert outcome.result.reason == "within the level"
    assert outcome.prompt_sha256 == prompt_sha256(chat.requests[0].messages)


def test_the_auditor_request_uses_the_json_budget() -> None:
    chat = ScriptedChat(json_reply({"verdict": "block", "reason": "leaks"}))
    outcome = _outcome(chat)

    request = chat.requests[0]
    budget = BUDGETS["auditor"]
    assert request.purpose == "auditor"
    assert request.model == "audit-model"
    assert request.json is True
    assert request.timeout == budget.timeout
    assert request.max_tokens == budget.max_tokens
    assert request.temperature == budget.temperature == 0.0
    assert outcome.result is not None


def test_revise_is_parsed_with_its_rewrite() -> None:
    chat = ScriptedChat(
        json_reply(
            {
                "verdict": "revise",
                "reason": "names a technique",
                "revised": "Ask what they have tried.",
            }
        )
    )

    outcome = _outcome(chat)

    assert outcome.result is not None
    assert outcome.result.verdict == "revise"
    assert outcome.result.revised == "Ask what they have tried."


def test_the_auditor_never_sees_evidence() -> None:
    chat = ScriptedChat(json_reply({"verdict": "allow"}))
    _outcome(chat)

    assert EVIDENCE_SENTINEL not in contents(chat)
    assert CHECK_OUTPUT not in contents(chat)


@pytest.mark.parametrize(
    "bad_reply",
    [
        "not JSON at all",
        '{"reason": "the verdict is missing"}',
        '{"verdict": "shrug"}',
        '{"verdict": "revise", "reason": "no rewrite"}',
    ],
)
def test_an_unreadable_verdict_gets_exactly_one_retry(bad_reply: str) -> None:
    chat = ScriptedChat(chat_reply(bad_reply), json_reply({"verdict": "allow"}))

    outcome = _outcome(chat)

    assert [request.purpose for request in chat.requests] == ["auditor", "auditor"]
    assert outcome.failed is False
    assert outcome.result is not None
    assert outcome.result.verdict == "allow"
    assert outcome.prompt_sha256 == prompt_sha256(chat.requests[-1].messages)


def test_a_second_bad_verdict_fails_closed_after_one_retry() -> None:
    chat = ScriptedChat(chat_reply("not JSON"), chat_reply("still not JSON"))

    outcome = _outcome(chat)

    assert len(chat.requests) == 2
    assert outcome.failed is True
    assert outcome.result is None
    assert outcome.error is not None
    assert "unusable" in outcome.error
    assert outcome.reply is not None
    assert outcome.prompt_sha256 == prompt_sha256(chat.requests[-1].messages)


def test_a_model_error_fails_closed_without_a_retry() -> None:
    chat = ScriptedChat(ChatError("provider is down", network=True))

    outcome = _outcome(chat)

    assert len(chat.requests) == 1
    assert outcome.failed is True
    assert outcome.result is None
    assert outcome.reply is None
    assert outcome.prompt_sha256 is None
    assert outcome.error is not None
    assert "unavailable" in outcome.error


def test_a_model_error_on_the_retry_still_fails_closed() -> None:
    first = chat_reply("not JSON")
    chat = ScriptedChat(first, ChatError("timed out", network=True))

    outcome = _outcome(chat)

    assert len(chat.requests) == 2
    assert outcome.failed is True
    assert outcome.result is None
    assert outcome.reply is first
    assert outcome.prompt_sha256 == prompt_sha256(chat.requests[0].messages)
    assert outcome.error is not None
    assert "unavailable" in outcome.error

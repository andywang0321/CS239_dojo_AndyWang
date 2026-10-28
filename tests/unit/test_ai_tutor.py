"""The tutor use case: hint level, audit, delivery and the fail-closed path."""

import socket

import pytest

from dojo.app.ai.context import TutorView
from dojo.app.ai.request import BUDGETS, prompt_sha256
from dojo.app.ai.spec import AgentSpec
from dojo.app.ai.tutor import ask
from dojo.app.llm import ChatError
from dojo.domain.hints import DEFAULT_HINT_POLICY
from unit.ai_doubles import (
    CHECK_OUTPUT,
    EVIDENCE_SENTINEL,
    FILES,
    STATEMENT,
    TURNS,
    ScriptedChat,
    chat_reply,
    contents,
    json_reply,
)

TUTOR = AgentSpec(
    capability="assist",
    purpose="tutor",
    system="You are the tutor.",
    model="tutor-model",
    hint_policy=DEFAULT_HINT_POLICY,
)
AUDITOR = AgentSpec(
    capability="audit",
    purpose="auditor",
    system="You are the auditor.",
    model="audit-model",
    hint_policy=None,
)


def _view(level: int = 0, question: str = "Why does a set help here?") -> TutorView:
    return TutorView(
        statement=STATEMENT,
        files=FILES,
        check_output=CHECK_OUTPUT,
        turns=TURNS,
        question=question,
        level=level,
    )


def _allowed() -> ScriptedChat:
    return ScriptedChat(
        chat_reply("Would a set remove duplicates?"),
        json_reply({"verdict": "allow", "reason": "within the level"}),
    )


def test_allow_delivers_the_candidate_and_advances_one_level() -> None:
    chat = _allowed()

    result = ask(TUTOR, AUDITOR, _view(), chat)

    assert result.delivered is True
    assert result.text == "Would a set remove duplicates?"
    assert result.level == 0
    assert result.next_level == 1
    assert result.audit_failed is False
    assert result.reason == "within the level"
    assert result.tutor_reply is not None
    assert result.audit_reply is not None
    assert len(chat.requests) == 2
    assert [request.purpose for request in chat.requests] == ["tutor", "auditor"]
    assert result.tutor_prompt_sha256 == prompt_sha256(chat.requests[0].messages)
    assert result.audit_prompt_sha256 == prompt_sha256(chat.requests[1].messages)


def test_the_tutor_and_auditor_use_their_role_budgets() -> None:
    chat = _allowed()

    ask(TUTOR, AUDITOR, _view(), chat)

    tutor, auditor = chat.requests
    assert tutor.model == "tutor-model"
    assert tutor.json is False
    assert tutor.timeout == BUDGETS["tutor"].timeout
    assert tutor.max_tokens == BUDGETS["tutor"].max_tokens
    assert tutor.temperature == BUDGETS["tutor"].temperature
    assert auditor.model == "audit-model"
    assert auditor.json is True
    assert auditor.timeout == BUDGETS["auditor"].timeout
    assert auditor.max_tokens == BUDGETS["auditor"].max_tokens
    assert auditor.temperature == 0.0


def test_the_tutor_sees_the_question_last_and_the_auditor_sees_the_candidate() -> None:
    chat = _allowed()
    view = _view()

    ask(TUTOR, AUDITOR, view, chat)

    tutor_messages = chat.requests[0].messages
    assert tutor_messages[-1].role == "user"
    assert tutor_messages[-1].content == view.question
    assert "Current hint level: articulate" in tutor_messages[0].content
    assert DEFAULT_HINT_POLICY.at(0).may in tutor_messages[0].content
    audit_context = chat.requests[1].messages[1].content
    assert "Would a set remove duplicates?" in audit_context
    assert DEFAULT_HINT_POLICY.at(0).name in audit_context
    assert DEFAULT_HINT_POLICY.at(0).may in audit_context
    assert EVIDENCE_SENTINEL not in contents(chat)


def test_revise_delivers_the_rewrite_and_advances() -> None:
    chat = ScriptedChat(
        chat_reply("Use a hash set and loop over the list."),
        json_reply(
            {
                "verdict": "revise",
                "reason": "names the technique",
                "revised": "Which approach keeps only first occurrences?",
            }
        ),
    )

    result = ask(TUTOR, AUDITOR, _view(level=1), chat)

    assert result.delivered is True
    assert result.text == "Which approach keeps only first occurrences?"
    assert result.level == 1
    assert result.next_level == 2
    assert result.tutor_reply is not None
    assert result.audit_reply is not None


def test_block_withholds_and_leaves_the_session_level_unchanged() -> None:
    chat = ScriptedChat(
        chat_reply("Just use a set comprehension."),
        json_reply({"verdict": "block", "reason": "reveals the answer"}),
    )

    result = ask(TUTOR, AUDITOR, _view(level=1), chat)

    assert result.delivered is False
    assert result.text == ""
    assert result.level == 1
    assert result.next_level == 1
    assert result.audit_failed is False
    assert result.reason == "reveals the answer"
    assert result.tutor_reply is not None
    assert result.audit_reply is not None


def test_a_delivery_at_the_last_level_stays_capped() -> None:
    result = ask(TUTOR, AUDITOR, _view(level=2), _allowed())

    assert result.delivered is True
    assert result.level == 2
    assert result.next_level == 2


def test_a_reset_marker_answers_at_level_zero_and_a_delivery_advances_from_there() -> None:
    chat = ScriptedChat(
        chat_reply("What have you tried so far?"),
        json_reply({"verdict": "allow"}),
    )

    result = ask(TUTOR, AUDITOR, _view(level=2, question="I'm stuck"), chat)

    assert result.text == "What have you tried so far?"
    assert result.level == 0
    assert result.next_level == 1
    assert DEFAULT_HINT_POLICY.at(0).name in chat.requests[0].messages[0].content


def test_a_withheld_answer_after_a_reset_keeps_the_session_level() -> None:
    chat = ScriptedChat(
        chat_reply("Use a set."),
        json_reply({"verdict": "block", "reason": "leaks"}),
    )

    result = ask(TUTOR, AUDITOR, _view(level=2, question="no idea"), chat)

    assert result.delivered is False
    assert result.level == 0
    assert result.next_level == 2


def test_one_bad_audit_is_retried_and_the_answer_is_delivered() -> None:
    chat = ScriptedChat(
        chat_reply("Hint."),
        chat_reply("not JSON"),
        json_reply({"verdict": "allow"}),
    )

    result = ask(TUTOR, AUDITOR, _view(), chat)

    assert [request.purpose for request in chat.requests] == ["tutor", "auditor", "auditor"]
    assert result.delivered is True
    assert result.audit_failed is False


def test_two_bad_audits_fail_closed_and_do_not_advance() -> None:
    chat = ScriptedChat(chat_reply("Hint."), chat_reply("not JSON"), chat_reply("nope"))

    result = ask(TUTOR, AUDITOR, _view(level=1), chat)

    assert len(chat.requests) == 3
    assert result.delivered is False
    assert result.text == ""
    assert result.audit_failed is True
    assert result.next_level == 1
    assert result.reason.startswith("leak check failed:")
    assert result.audit_reply is not None
    assert result.audit_prompt_sha256 == prompt_sha256(chat.requests[-1].messages)


def test_an_auditor_model_error_withholds_without_a_retry() -> None:
    chat = ScriptedChat(chat_reply("Hint."), ChatError("auditor timed out", network=True))

    result = ask(TUTOR, AUDITOR, _view(level=1), chat)

    assert len(chat.requests) == 2
    assert result.delivered is False
    assert result.audit_failed is True
    assert result.next_level == 1
    assert result.audit_reply is None
    assert result.audit_prompt_sha256 is None
    assert result.reason.startswith("leak check failed:")


def test_a_tutor_model_error_withholds_without_auditing() -> None:
    chat = ScriptedChat(ChatError("no provider key", status=401))

    result = ask(TUTOR, AUDITOR, _view(level=1), chat)

    assert len(chat.requests) == 1
    assert result.delivered is False
    assert result.audit_failed is False
    assert result.next_level == 1
    assert result.tutor_reply is None
    assert result.tutor_prompt_sha256 is None
    assert "tutor is unavailable" in result.reason


def test_an_empty_tutor_answer_is_withheld_without_auditing() -> None:
    chat = ScriptedChat(chat_reply("   \n"))

    result = ask(TUTOR, AUDITOR, _view(), chat)

    assert len(chat.requests) == 1
    assert result.delivered is False
    assert result.audit_failed is False
    assert result.reason == "the tutor returned an empty answer"
    assert result.tutor_reply is not None
    assert result.tutor_prompt_sha256 == prompt_sha256(chat.requests[0].messages)


def test_a_tutor_spec_without_a_policy_is_withheld_without_a_call() -> None:
    spec = AgentSpec(
        capability="assist",
        purpose="tutor",
        system="You are the tutor.",
        model="tutor-model",
        hint_policy=None,
    )
    chat = ScriptedChat()

    result = ask(spec, AUDITOR, _view(level=1), chat)

    assert chat.requests == []
    assert result.delivered is False
    assert result.level == 1
    assert result.next_level == 1
    assert result.reason == "no hint policy is configured"


def test_the_tutor_flow_does_not_open_a_socket(monkeypatch: pytest.MonkeyPatch) -> None:
    def refuse(*args: object, **kwargs: object) -> None:
        raise AssertionError("the agent runtime must not touch the network")

    monkeypatch.setattr(socket, "socket", refuse)
    monkeypatch.setattr(socket, "create_connection", refuse)

    result = ask(TUTOR, AUDITOR, _view(), _allowed())

    assert result.delivered is True

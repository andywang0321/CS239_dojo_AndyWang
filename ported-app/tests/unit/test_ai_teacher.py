"""The teacher use case: one call, no audit, and no item statement in the context."""

from dojo.app.ai.context import TeacherView
from dojo.app.ai.request import BUDGETS, prompt_sha256
from dojo.app.ai.spec import AgentSpec
from dojo.app.ai.teacher import reply
from dojo.app.llm import ChatError, ChatMessage
from unit.ai_doubles import (
    EVIDENCE_SENTINEL,
    ITEM_ID_SENTINEL,
    STATEMENT,
    ScriptedChat,
    chat_reply,
    contents,
)

SPEC = AgentSpec(
    capability="instruct",
    purpose="teacher",
    system="You are the teacher.",
    model="teacher-model",
    hint_policy=None,
)
VIEW = TeacherView(
    curriculum_title="Example",
    topic_title="Hash tables",
    topic_summary="Key to value lookup.",
    learner_summary="New to collections; comfortable with loops.",
    turns=(
        ChatMessage("user", "What is a hash table?"),
        ChatMessage("assistant", "A map from keys to values."),
        ChatMessage("user", "Why is lookup constant time?"),
    ),
)


def test_a_reply_is_returned_with_its_request_fingerprint() -> None:
    chat = ScriptedChat(chat_reply("  Because the hash finds a bucket.  "))

    result = reply(SPEC, VIEW, chat)

    assert result.text == "Because the hash finds a bucket."
    assert result.error is None
    assert result.reply is not None
    assert result.prompt_sha256 == prompt_sha256(chat.requests[0].messages)


def test_the_teacher_uses_the_long_budget_and_one_call() -> None:
    chat = ScriptedChat(chat_reply("A primer."))

    reply(SPEC, VIEW, chat)

    request = chat.requests[0]
    budget = BUDGETS["teacher"]
    assert [candidate.purpose for candidate in chat.requests] == ["teacher"]
    assert request.model == "teacher-model"
    assert request.json is False
    assert request.timeout == budget.timeout
    assert request.max_tokens == budget.max_tokens
    assert request.temperature == budget.temperature


def test_the_teacher_context_has_topic_and_learner_but_no_item() -> None:
    chat = ScriptedChat(chat_reply("A primer."))

    reply(SPEC, VIEW, chat)

    messages = chat.requests[0].messages
    assert messages[0].role == "system"
    assert "You are the teacher." in messages[0].content
    context = messages[1].content
    assert "Example" in context
    assert "Hash tables" in context
    assert "Key to value lookup." in context
    assert "comfortable with loops" in context
    assert STATEMENT not in contents(chat)
    assert ITEM_ID_SENTINEL not in contents(chat)
    assert EVIDENCE_SENTINEL not in contents(chat)
    assert messages[2:] == VIEW.turns


def test_a_teacher_view_cannot_carry_the_item_or_evidence() -> None:
    fields = set(TeacherView.__dataclass_fields__)

    assert not fields & {"statement", "item", "item_id", "files", "evidence", "check_output"}


def test_a_model_error_is_a_typed_failure() -> None:
    chat = ScriptedChat(ChatError("teacher provider down", network=True))

    result = reply(SPEC, VIEW, chat)

    assert result.text == ""
    assert result.reply is None
    assert result.prompt_sha256 is None
    assert result.error is not None
    assert "teacher is unavailable" in result.error
    assert len(chat.requests) == 1

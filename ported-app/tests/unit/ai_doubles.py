"""Doubles and fixed material shared by the agent tests."""

import json
from datetime import UTC, datetime

from dojo.app.llm import ChatReply, ChatRequest
from dojo.domain.learning import SubmissionFile, Turn

NOW = datetime(2026, 10, 27, 9, 0, tzinfo=UTC)
STATEMENT = "Implement shout(word), which returns the word in upper case."
FILES = (
    SubmissionFile(path="solution.py", content="def shout(word):\n    return word\n"),
    SubmissionFile(path="notes.txt", content="I think upper() is involved.\n"),
)
CHECK_OUTPUT = "1 test failed: shout('hi') == 'hi'"
TURNS = (
    Turn(role="student", content="I tried word.upper().", created_at=NOW),
    Turn(role="tutor", content="What did that attempt return?", created_at=NOW),
)
EVIDENCE_SENTINEL = "hidden-test-42: passed"
ITEM_ID_SENTINEL = "shout-item-id"


class ScriptedChat:
    """A `Chat` double: returns scripted replies in order and records every request."""

    def __init__(self, *replies: ChatReply | Exception) -> None:
        self.replies = list(replies)
        self.requests: list[ChatRequest] = []

    def complete(self, request: ChatRequest) -> ChatReply:
        self.requests.append(request)
        if not self.replies:
            raise AssertionError("ScriptedChat has no scripted reply left")
        reply = self.replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        return reply


def chat_reply(text: str) -> ChatReply:
    return ChatReply(text=text, provider="scripted", model="test-model", latency_ms=7)


def json_reply(payload: object) -> ChatReply:
    return chat_reply(json.dumps(payload))


def contents(chat: ScriptedChat) -> str:
    """Every message content sent through the double, joined for absence assertions."""
    return "\n".join(message.content for request in chat.requests for message in request.messages)

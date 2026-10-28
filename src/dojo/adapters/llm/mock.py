"""A deterministic gateway for an offline demo or a machine without a key.

The answer is keyed by `ChatRequest.purpose`, never by prompt text. JSON roles always
answer JSON; a text role asked for JSON is wrapped so the reply still parses.
"""

import json
from typing import Any

from dojo.app.llm import ChatReply, ChatRequest

TUTOR_ANSWER = "Mock tutor: try the simplest example first, then check what happens at the edges."
TEACHER_ANSWER = "Mock teacher: state the invariant in one sentence, then test it on a small input."
_REVIEW: dict[str, Any] = {
    "summary": "The submission addresses the task; this is a mock review.",
    "strengths": ["the approach is stated clearly"],
    "improvements": ["add a test for the empty input"],
    "next_steps": ["revisit the edge cases in a week"],
    "quality": 0.8,
}


class MockChat:
    """No network, no clock, no state: the same request always gets the same reply."""

    def complete(self, request: ChatRequest) -> ChatReply:
        return ChatReply(text=_answer(request), provider="mock", model="mock", latency_ms=0)


def _answer(request: ChatRequest) -> str:
    if request.purpose == "auditor":
        return _json({"verdict": "allow", "reason": "mock"})
    if request.purpose == "reviewer":
        return _json(_REVIEW)
    text = TEACHER_ANSWER if request.purpose == "teacher" else TUTOR_ANSWER
    return _json({"text": text}) if request.json else text


def _json(payload: Any) -> str:
    return json.dumps(payload, ensure_ascii=False, separators=(",", ":"))

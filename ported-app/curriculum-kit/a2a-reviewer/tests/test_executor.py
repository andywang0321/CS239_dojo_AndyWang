"""Tests for the message-only A2A executor."""

import asyncio
import json

from a2a.helpers import get_message_text, new_text_message
from a2a.server.agent_execution import RequestContext
from a2a.server.context import ServerCallContext
from a2a.server.events import Event, EventQueue
from a2a.types import Message, Role, SendMessageRequest

from a2a_reviewer.contracts import ReviewResult
from a2a_reviewer.executor import ReviewExecutor
from a2a_reviewer.review import review
from tests.support import make_request


class RecordingQueue(EventQueue):
    """A queue double that records what the executor enqueues."""

    def __init__(self) -> None:
        self.events: list[Event] = []

    async def enqueue_event(self, event: Event) -> None:
        self.events.append(event)


def _execute(payload: str) -> list[Event]:
    message = new_text_message(payload, role=Role.ROLE_USER)
    context = RequestContext(
        call_context=ServerCallContext(),
        request=SendMessageRequest(message=message),
    )
    queue = RecordingQueue()
    asyncio.run(ReviewExecutor().execute(context, queue))
    return queue.events


def _only_agent_message(events: list[Event]) -> Message:
    assert len(events) == 1
    message = events[0]
    assert isinstance(message, Message)
    assert message.role == Role.ROLE_AGENT
    return message


def test_valid_request_enqueues_one_agent_review_message() -> None:
    events = _execute(make_request().model_dump_json())

    message = _only_agent_message(events)
    result = ReviewResult.model_validate_json(get_message_text(message))
    assert result == review(make_request())


def test_invalid_json_returns_an_error_text_instead_of_raising() -> None:
    events = _execute("{not json")

    message = _only_agent_message(events)
    text = get_message_text(message)
    assert text.startswith("review unavailable: invalid review.v1 request:")
    assert "Invalid JSON" in text


def test_missing_required_fields_are_reported() -> None:
    events = _execute('{"contract": "review.v1"}')

    message = _only_agent_message(events)
    text = get_message_text(message)
    assert text.startswith("review unavailable: invalid review.v1 request:")
    assert "curriculum" in text


def test_out_of_range_grade_is_reported() -> None:
    payload = json.loads(make_request().model_dump_json())
    payload["grade"] = 9

    events = _execute(json.dumps(payload))

    message = _only_agent_message(events)
    text = get_message_text(message)
    assert text.startswith("review unavailable: invalid review.v1 request:")
    assert "grade" in text


def test_empty_input_returns_an_error_text() -> None:
    events = _execute("")

    message = _only_agent_message(events)
    assert get_message_text(message).startswith("review unavailable:")


def test_cancel_is_a_no_op() -> None:
    message = new_text_message("{}", role=Role.ROLE_USER)
    context = RequestContext(
        call_context=ServerCallContext(),
        request=SendMessageRequest(message=message),
    )
    queue = RecordingQueue()

    asyncio.run(ReviewExecutor().cancel(context, queue))

    assert queue.events == []

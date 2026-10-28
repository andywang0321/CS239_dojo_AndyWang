"""The Anthropic messages wire: system separation, the forced JSON tool and parsing."""

import json
from collections.abc import Callable
from dataclasses import replace

import httpx
import pytest

from dojo.adapters.llm import build_chat
from dojo.app.llm import Chat, ChatError, ChatMessage, ChatRequest
from dojo.domain.settings import Settings

KEY = "anthropic-secret"
ENV = {"ANTHROPIC_API_KEY": KEY}
REQUEST = ChatRequest(
    purpose="reviewer",
    model="claude-test",
    messages=(
        ChatMessage(role="system", content="System prompt."),
        ChatMessage(role="user", content="First question."),
        ChatMessage(role="assistant", content="Prior answer."),
        ChatMessage(role="user", content="Second question."),
    ),
    json=True,
    temperature=0.0,
    max_tokens=256,
    timeout=10.0,
)
JSON_PAYLOAD = {
    "id": "msg_test",
    "model": "claude-test-2026",
    "content": [
        {"type": "text", "text": "Here is the object."},
        {"type": "tool_use", "name": "emit_json", "input": {"summary": "fine"}},
    ],
    "usage": {"input_tokens": 13, "output_tokens": 4},
    "stop_reason": "tool_use",
}


def _chat(
    handler: Callable[[httpx.Request], httpx.Response],
    *,
    base_url: str | None = None,
) -> Chat:
    settings = Settings(provider="anthropic", base_url=base_url)
    return build_chat(settings, env=ENV, transport=httpx.MockTransport(handler))


def test_the_messages_request_shape() -> None:
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(
            200,
            json={
                "model": "claude-test-2026",
                "content": [{"type": "text", "text": "hello"}],
                "usage": {"input_tokens": 3, "output_tokens": 2},
            },
        )

    reply = _chat(handler).complete(replace(REQUEST, json=False))
    request = seen[0]

    assert request.method == "POST"
    assert str(request.url) == "https://api.anthropic.com/v1/messages"
    assert request.headers["x-api-key"] == KEY
    assert request.headers["anthropic-version"] == "2023-06-01"
    assert request.headers["content-type"] == "application/json"
    assert "authorization" not in request.headers
    assert request.extensions["timeout"]["read"] == 10.0
    assert json.loads(request.content) == {
        "model": "claude-test",
        "system": "System prompt.",
        "messages": [
            {"role": "user", "content": "First question."},
            {"role": "assistant", "content": "Prior answer."},
            {"role": "user", "content": "Second question."},
        ],
        "max_tokens": 256,
        "temperature": 0.0,
    }
    assert KEY.encode() not in request.content
    assert reply.text == "hello"
    assert reply.provider == "anthropic"
    assert reply.model == "claude-test-2026"
    assert reply.prompt_tokens == 3
    assert reply.completion_tokens == 2


def test_json_mode_forces_the_emit_json_tool() -> None:
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(200, json=JSON_PAYLOAD)

    reply = _chat(handler).complete(REQUEST)
    body = json.loads(seen[0].content)

    assert [tool["name"] for tool in body["tools"]] == ["emit_json"]
    assert body["tools"][0]["input_schema"]["type"] == "object"
    assert body["tool_choice"] == {"type": "tool", "name": "emit_json"}
    assert "response_format" not in body
    assert json.loads(reply.text) == {"summary": "fine"}
    assert reply.model == "claude-test-2026"
    assert reply.prompt_tokens == 13
    assert reply.completion_tokens == 4


def test_text_blocks_are_concatenated() -> None:
    def handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={
                "content": [
                    {"type": "text", "text": "first "},
                    {"type": "text", "text": "second"},
                ]
            },
        )

    reply = _chat(handler).complete(replace(REQUEST, json=False))

    assert reply.text == "first second"
    assert reply.model == "claude-test"
    assert reply.prompt_tokens is None
    assert reply.completion_tokens is None


def test_prose_is_passed_through_when_json_was_requested() -> None:
    def handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={"content": [{"type": "text", "text": '{"summary":"prose"}'}]},
        )

    reply = _chat(handler).complete(REQUEST)

    assert json.loads(reply.text) == {"summary": "prose"}


def test_multiple_system_messages_are_joined() -> None:
    seen: list[httpx.Request] = []
    request = replace(
        REQUEST,
        messages=(
            ChatMessage(role="system", content="one"),
            ChatMessage(role="system", content="two"),
            ChatMessage(role="user", content="question"),
        ),
        json=False,
    )

    def handler(call: httpx.Request) -> httpx.Response:
        seen.append(call)
        return httpx.Response(200, json={"content": [{"type": "text", "text": "ok"}]})

    _chat(handler).complete(request)

    body = json.loads(seen[0].content)
    assert body["system"] == "one\n\ntwo"
    assert body["messages"] == [{"role": "user", "content": "question"}]


def test_the_base_url_override_reaches_the_wire() -> None:
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(200, json={"content": [{"type": "text", "text": "ok"}]})

    _chat(handler, base_url="http://localhost:9000/").complete(replace(REQUEST, json=False))

    assert str(seen[0].url) == "http://localhost:9000/v1/messages"


def test_a_401_is_not_retried() -> None:
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(401, text="bad key")

    with pytest.raises(ChatError) as caught:
        _chat(handler).complete(REQUEST)

    assert caught.value.status == 401
    assert caught.value.network is False
    assert len(seen) == 1


def test_a_missing_content_list_is_a_malformed_response() -> None:
    def handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"content": "nope"})

    with pytest.raises(ChatError, match="no content blocks"):
        _chat(handler).complete(REQUEST)


def test_a_malformed_tool_call_is_a_typed_error() -> None:
    def handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={"content": [{"type": "tool_use", "name": "emit_json", "input": "nope"}]},
        )

    with pytest.raises(ChatError, match="malformed tool call"):
        _chat(handler).complete(REQUEST)

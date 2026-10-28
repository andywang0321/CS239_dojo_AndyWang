"""The OpenAI-compatible wire: request shape, JSON mode, parsing, errors and retries."""

import json
from collections.abc import Callable
from dataclasses import replace

import httpx
import pytest

from dojo.adapters.llm import build_chat
from dojo.app.llm import Chat, ChatError, ChatMessage, ChatRequest
from dojo.domain.settings import Settings

DEEPSEEK_KEY = "deepseek-secret"
OPENAI_KEY = "openai-secret"
ENV = {"DEEPSEEK_API_KEY": DEEPSEEK_KEY, "OPENAI_API_KEY": OPENAI_KEY}
REQUEST = ChatRequest(
    purpose="reviewer",
    model="test-model",
    messages=(
        ChatMessage(role="system", content="System prompt."),
        ChatMessage(role="user", content="User prompt."),
    ),
    json=True,
    temperature=0.2,
    max_tokens=512,
    timeout=5.0,
)
PAYLOAD = {
    "id": "chatcmpl-test",
    "model": "deepseek-2026",
    "choices": [{"index": 0, "message": {"role": "assistant", "content": '{"summary":"ok"}'}}],
    "usage": {"prompt_tokens": 11, "completion_tokens": 7},
}


def _chat(
    handler: Callable[[httpx.Request], httpx.Response],
    *,
    provider: str = "deepseek",
) -> Chat:
    settings = Settings(provider=provider)
    return build_chat(settings, env=ENV, transport=httpx.MockTransport(handler))


def test_the_json_request_shape() -> None:
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(200, json=PAYLOAD)

    reply = _chat(handler).complete(REQUEST)
    request = seen[0]

    assert request.method == "POST"
    assert str(request.url) == "https://api.deepseek.com/chat/completions"
    assert request.headers["authorization"] == f"Bearer {DEEPSEEK_KEY}"
    assert request.headers["content-type"] == "application/json"
    assert request.extensions["timeout"]["read"] == 5.0
    assert json.loads(request.content) == {
        "model": "test-model",
        "messages": [
            {"role": "system", "content": "System prompt."},
            {"role": "user", "content": "User prompt."},
        ],
        "temperature": 0.2,
        "max_tokens": 512,
        "response_format": {"type": "json_object"},
    }
    assert DEEPSEEK_KEY.encode() not in request.content
    assert reply.text == '{"summary":"ok"}'
    assert reply.provider == "deepseek"
    assert reply.model == "deepseek-2026"
    assert reply.prompt_tokens == 11
    assert reply.completion_tokens == 7
    assert isinstance(reply.latency_ms, int)
    assert reply.latency_ms >= 0


def test_text_mode_omits_the_json_response_format() -> None:
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(200, json=PAYLOAD)

    _chat(handler).complete(replace(REQUEST, json=False))

    body = json.loads(seen[0].content)
    assert "response_format" not in body


def test_the_openai_provider_uses_its_own_url_and_key() -> None:
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(200, json=PAYLOAD)

    _chat(handler, provider="openai").complete(REQUEST)

    assert str(seen[0].url) == "https://api.openai.com/v1/chat/completions"
    assert seen[0].headers["authorization"] == f"Bearer {OPENAI_KEY}"


def test_missing_usage_and_model_fall_back_cleanly() -> None:
    def handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"choices": [{"message": {"content": "plain text"}}]})

    reply = _chat(handler).complete(replace(REQUEST, json=False))

    assert reply.text == "plain text"
    assert reply.model == "test-model"
    assert reply.prompt_tokens is None
    assert reply.completion_tokens is None


@pytest.mark.parametrize("status", [400, 401, 429])
def test_a_4xx_answer_is_not_retried(status: int) -> None:
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(status, text="the provider said no")

    with pytest.raises(ChatError) as caught:
        _chat(handler).complete(REQUEST)

    assert caught.value.status == status
    assert caught.value.network is False
    assert len(seen) == 1
    assert "the provider said no" in str(caught.value)


def test_an_error_body_is_truncated_and_the_key_is_redacted() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(401, text=f"{DEEPSEEK_KEY} {'x' * 800}")

    with pytest.raises(ChatError) as caught:
        _chat(handler).complete(REQUEST)

    message = str(caught.value)
    assert DEEPSEEK_KEY not in message
    assert "[redacted]" in message
    assert len(message) < 400


def test_a_5xx_answer_is_retried_once_then_succeeds() -> None:
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        if len(seen) == 1:
            return httpx.Response(500, text="overloaded")
        return httpx.Response(200, json=PAYLOAD)

    reply = _chat(handler).complete(REQUEST)

    assert reply.text == '{"summary":"ok"}'
    assert len(seen) == 2


def test_a_second_5xx_answer_fails_with_the_status() -> None:
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(500, text="still overloaded")

    with pytest.raises(ChatError) as caught:
        _chat(handler).complete(REQUEST)

    assert caught.value.status == 500
    assert caught.value.network is False
    assert len(seen) == 2
    assert "still overloaded" in str(caught.value)


def test_a_network_error_is_retried_once_then_succeeds() -> None:
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        if len(seen) == 1:
            raise httpx.ConnectError("connection refused", request=request)
        return httpx.Response(200, json=PAYLOAD)

    reply = _chat(handler).complete(REQUEST)

    assert reply.text == '{"summary":"ok"}'
    assert len(seen) == 2


def test_a_second_network_error_is_a_network_failure() -> None:
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        raise httpx.ConnectError("connection refused", request=request)

    with pytest.raises(ChatError) as caught:
        _chat(handler).complete(REQUEST)

    assert caught.value.network is True
    assert caught.value.status is None
    assert len(seen) == 2
    assert "connection refused" in str(caught.value)


def test_a_timeout_is_a_network_failure() -> None:
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        raise httpx.ReadTimeout("too slow", request=request)

    with pytest.raises(ChatError) as caught:
        _chat(handler).complete(REQUEST)

    assert caught.value.network is True
    assert caught.value.status is None
    assert len(seen) == 2
    assert "timed out after 5s" in str(caught.value)


def test_a_malformed_body_is_not_retried() -> None:
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(200, text="this is not json")

    with pytest.raises(ChatError) as caught:
        _chat(handler).complete(REQUEST)

    assert caught.value.network is False
    assert caught.value.status is None
    assert len(seen) == 1
    assert "malformed JSON" in str(caught.value)


def test_a_malformed_completion_is_not_retried() -> None:
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(200, json={"choices": []})

    with pytest.raises(ChatError, match="no completion choices"):
        _chat(handler).complete(REQUEST)

    assert len(seen) == 1

"""Gateway construction: provider selection, keys, base URL, mock answers and laziness."""

import json
import subprocess
import sys
from collections.abc import Callable
from dataclasses import replace

import httpx
import pytest

from dojo.adapters.llm import MockChat, build_chat
from dojo.adapters.llm.providers import (
    API_KEY_ENV,
    MOCK_DEFAULT_MODEL,
    PROVIDERS,
    default_model_for,
)
from dojo.app.llm import Chat, ChatError, ChatMessage, ChatRequest
from dojo.domain.settings import Settings
from dojo.protocol.contracts import ReviewResult

KEYS = {"DOJO_API_KEY": "dojo-secret"}
REQUEST = ChatRequest(
    purpose="tutor",
    model="test-model",
    messages=(
        ChatMessage(role="system", content="Be brief."),
        ChatMessage(role="user", content="Help me."),
    ),
)


def _chat(
    handler: Callable[[httpx.Request], httpx.Response],
    *,
    provider: str = "deepseek",
    base_url: str | None = None,
    env: dict[str, str] | None = None,
) -> Chat:
    settings = Settings(provider=provider, base_url=base_url)
    return build_chat(
        settings, env=KEYS if env is None else env, transport=httpx.MockTransport(handler)
    )


def _ok(_request: httpx.Request) -> httpx.Response:
    return httpx.Response(
        200,
        json={
            "model": "answered-by",
            "choices": [{"message": {"content": "hello"}}],
        },
    )


@pytest.mark.parametrize("provider", ["deepseek", "openai", "anthropic"])
def test_a_missing_key_is_a_typed_error(provider: str) -> None:
    with pytest.raises(ChatError) as caught:
        build_chat(Settings(provider=provider), env={})

    message = str(caught.value)
    assert caught.value.network is False
    assert caught.value.status is None
    assert message.startswith("DOJO_API_KEY is not set")
    assert "mock" in message


def test_a_blank_key_is_missing() -> None:
    with pytest.raises(ChatError, match="DOJO_API_KEY is not set"):
        build_chat(Settings(provider="deepseek"), env={"DOJO_API_KEY": "   "})


def test_provider_specific_keys_are_not_read() -> None:
    env = {
        "DEEPSEEK_API_KEY": "deepseek-secret",
        "OPENAI_API_KEY": "openai-secret",
        "ANTHROPIC_API_KEY": "anthropic-secret",
        "DOJO_DEEPSEEK_API_KEY": "dojo-deepseek-secret",
    }

    with pytest.raises(ChatError, match="DOJO_API_KEY is not set") as caught:
        build_chat(Settings(provider="deepseek"), env=env)

    assert "deepseek-secret" not in str(caught.value)


def test_an_unknown_provider_is_a_typed_error() -> None:
    with pytest.raises(ChatError) as caught:
        build_chat(Settings(provider="nope"), env=KEYS)

    assert caught.value.network is False
    assert "nope" in str(caught.value)
    assert "mock" in str(caught.value)


@pytest.mark.parametrize(
    ("provider", "model"),
    [
        ("deepseek", "deepseek-chat"),
        ("openai", "gpt-4.1-mini"),
        ("anthropic", "claude-sonnet-4-5"),
        ("mock", "mock"),
    ],
)
def test_each_provider_table_entry_has_its_default_model(provider: str, model: str) -> None:
    assert default_model_for(provider) == model
    if provider != "mock":
        assert PROVIDERS[provider].default_model == model


def test_an_unknown_provider_has_no_default_model() -> None:
    assert default_model_for("nope") is None


def test_the_one_key_and_the_mock_defaults_are_named() -> None:
    assert API_KEY_ENV == "DOJO_API_KEY"
    assert MOCK_DEFAULT_MODEL == "mock"


def test_the_mock_provider_needs_no_key() -> None:
    chat = build_chat(Settings(provider="mock"), env={})

    assert isinstance(chat, MockChat)


def test_the_mock_is_deterministic() -> None:
    chat = build_chat(Settings(provider="mock"), env={})

    first = chat.complete(REQUEST)
    second = chat.complete(REQUEST)

    assert first == second
    assert (first.provider, first.model, first.latency_ms) == ("mock", "mock", 0)


@pytest.mark.parametrize("purpose", ["tutor", "teacher"])
def test_the_mock_returns_short_harmless_text(purpose: str) -> None:
    reply = MockChat().complete(replace(REQUEST, purpose=purpose))

    assert reply.text
    assert not reply.text.lstrip().startswith("{")


def test_the_mock_auditor_allows_with_a_reason() -> None:
    reply = MockChat().complete(replace(REQUEST, purpose="auditor", json=True))

    assert json.loads(reply.text) == {"verdict": "allow", "reason": "mock"}


def test_the_mock_reviewer_returns_a_valid_review_result() -> None:
    reply = MockChat().complete(replace(REQUEST, purpose="reviewer", json=True))

    review = ReviewResult.model_validate_json(reply.text)

    assert review.summary
    assert review.strengths
    assert review.improvements
    assert review.next_steps
    assert review.quality is not None


def test_the_mock_honours_json_mode_for_a_text_role() -> None:
    reply = MockChat().complete(replace(REQUEST, json=True))

    assert json.loads(reply.text)["text"]


def test_the_base_url_override_reaches_the_wire() -> None:
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return _ok(request)

    _chat(handler, base_url="http://localhost:1234/v1/").complete(REQUEST)

    assert str(seen[0].url) == "http://localhost:1234/v1/chat/completions"


@pytest.mark.parametrize(
    ("provider", "url"),
    [
        ("deepseek", "https://api.deepseek.com/chat/completions"),
        ("openai", "https://api.openai.com/v1/chat/completions"),
    ],
)
def test_the_openai_wire_uses_the_provider_default_base(provider: str, url: str) -> None:
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return _ok(request)

    _chat(handler, provider=provider).complete(REQUEST)

    assert str(seen[0].url) == url


def test_env_defaults_to_the_process_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DOJO_API_KEY", "process-secret")
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return _ok(request)

    build_chat(Settings(provider="deepseek"), transport=httpx.MockTransport(handler)).complete(
        REQUEST
    )

    assert seen[0].headers["authorization"] == "Bearer process-secret"


def test_importing_the_gateway_does_not_import_httpx() -> None:
    script = "import sys\nimport dojo.adapters.llm\nassert 'httpx' not in sys.modules\n"

    result = subprocess.run([sys.executable, "-c", script], capture_output=True, text=True)

    assert result.returncode == 0, result.stderr


def test_building_a_gateway_does_not_import_httpx_until_a_call() -> None:
    script = (
        "import sys\n"
        "from dojo.adapters.llm import build_chat\n"
        "from dojo.domain.settings import Settings\n"
        "build_chat(Settings(provider='deepseek'), env={'DOJO_API_KEY': 'secret'})\n"
        "assert 'httpx' not in sys.modules\n"
    )

    result = subprocess.run([sys.executable, "-c", script], capture_output=True, text=True)

    assert result.returncode == 0, result.stderr

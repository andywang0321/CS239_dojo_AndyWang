"""OpenAI-compatible chat completions: the wire DeepSeek and OpenAI share.

The only differences between the two providers are the base URL, the key environment
variable and the model the caller names, so one adapter covers both.
"""

import time
from collections.abc import Mapping
from typing import Any

lazy import httpx

from dojo.adapters.llm.client import elapsed_ms, post_json
from dojo.adapters.llm.providers import Provider
from dojo.app.llm import ChatError, ChatReply, ChatRequest


class OpenAICompatibleChat:
    """`Chat` over ``<base>/chat/completions``."""

    def __init__(
        self,
        *,
        provider: Provider,
        key: str,
        base_url: str,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        self._provider = provider
        self._key = key
        self._base_url = base_url.rstrip("/")
        self._transport = transport

    def complete(self, request: ChatRequest) -> ChatReply:
        started = time.monotonic()
        payload = post_json(
            label=self._provider.name,
            url=f"{self._base_url}/chat/completions",
            headers={
                "Authorization": f"Bearer {self._key}",
                "Content-Type": "application/json",
            },
            body=_body(request),
            timeout=request.timeout,
            transport=self._transport,
            secret=self._key,
        )
        text, model = _completion(payload, request.model, self._provider.name)
        prompt_tokens, completion_tokens = _usage(payload.get("usage"))
        return ChatReply(
            text=text,
            provider=self._provider.name,
            model=model,
            latency_ms=elapsed_ms(started),
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
        )


def _body(request: ChatRequest) -> dict[str, Any]:
    body: dict[str, Any] = {
        "model": request.model,
        "messages": [
            {"role": message.role, "content": message.content} for message in request.messages
        ],
        "temperature": request.temperature,
        "max_tokens": request.max_tokens,
    }
    if request.json:
        body["response_format"] = {"type": "json_object"}
    return body


def _completion(payload: Mapping[str, Any], fallback_model: str, label: str) -> tuple[str, str]:
    choices = payload.get("choices")
    if not isinstance(choices, list) or not choices:
        raise ChatError(f"{label} returned no completion choices")
    choice = choices[0]
    message = choice.get("message") if isinstance(choice, Mapping) else None
    content = message.get("content") if isinstance(message, Mapping) else None
    if not isinstance(content, str):
        raise ChatError(f"{label} returned no message content")
    model = payload.get("model")
    return content, model if isinstance(model, str) and model else fallback_model


def _usage(usage: Any) -> tuple[int | None, int | None]:
    if not isinstance(usage, Mapping):
        return None, None
    return _token(usage.get("prompt_tokens")), _token(usage.get("completion_tokens"))


def _token(value: Any) -> int | None:
    return value if isinstance(value, int) and not isinstance(value, bool) else None

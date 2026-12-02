"""Anthropic's messages API: system separate, and JSON via a forced tool call.

The messages API has no ``response_format``, so a JSON request asks Claude to call one
tool whose input is the object; the gateway returns that input as JSON text. A model that
answers in prose instead is passed through, and the agent layer decides how to parse it.
"""

import json
import time
from collections.abc import Mapping, Sequence
from typing import Any

lazy import httpx

from dojo.adapters.llm.client import elapsed_ms, post_json
from dojo.adapters.llm.providers import Provider
from dojo.app.llm import ChatError, ChatReply, ChatRequest

ANTHROPIC_VERSION = "2023-06-01"
JSON_TOOL_NAME = "emit_json"
JSON_TOOL: Mapping[str, Any] = {
    "name": JSON_TOOL_NAME,
    "description": "Return the requested result as a single JSON object.",
    "input_schema": {
        "type": "object",
        "properties": {},
        "additionalProperties": True,
    },
}


class AnthropicChat:
    """`Chat` over ``<base>/v1/messages``."""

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
            url=f"{self._base_url}/v1/messages",
            headers={
                "x-api-key": self._key,
                "anthropic-version": ANTHROPIC_VERSION,
                "content-type": "application/json",
            },
            body=_body(request),
            timeout=request.timeout,
            transport=self._transport,
            secret=self._key,
        )
        prompt_tokens, completion_tokens = _usage(payload.get("usage"))
        return ChatReply(
            text=_text(payload, request.json, self._provider.name),
            provider=self._provider.name,
            model=_model(payload, request.model),
            latency_ms=elapsed_ms(started),
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
        )


def _body(request: ChatRequest) -> dict[str, Any]:
    system = "\n\n".join(
        message.content for message in request.messages if message.role == "system"
    )
    body: dict[str, Any] = {
        "model": request.model,
        "messages": [
            {"role": message.role, "content": message.content}
            for message in request.messages
            if message.role != "system"
        ],
        "max_tokens": request.max_tokens,
        "temperature": request.temperature,
    }
    if system:
        body["system"] = system
    if request.json:
        body["tools"] = [JSON_TOOL]
        body["tool_choice"] = {"type": "tool", "name": JSON_TOOL_NAME}
    return body


def _text(payload: Mapping[str, Any], as_json: bool, label: str) -> str:
    blocks = payload.get("content")
    if not isinstance(blocks, list):
        raise ChatError(f"{label} returned no content blocks")
    if as_json:
        tool_input = _tool_input(blocks, label)
        if tool_input is not None:
            return json.dumps(tool_input, ensure_ascii=False, separators=(",", ":"))
    text = _text_of(blocks)
    if text:
        return text
    raise ChatError(f"{label} returned no text content")


def _tool_input(blocks: Sequence[Any], label: str) -> Mapping[str, Any] | None:
    for block in blocks:
        if not isinstance(block, Mapping) or block.get("type") != "tool_use":
            continue
        value = block.get("input")
        if isinstance(value, Mapping):
            return value
        raise ChatError(f"{label} returned a malformed tool call")
    return None


def _text_of(blocks: Sequence[Any]) -> str:
    parts: list[str] = []
    for block in blocks:
        if isinstance(block, Mapping) and block.get("type") == "text":
            value = block.get("text")
            if isinstance(value, str):
                parts.append(value)
    return "".join(parts)


def _model(payload: Mapping[str, Any], fallback: str) -> str:
    model = payload.get("model")
    return model if isinstance(model, str) and model else fallback


def _usage(usage: Any) -> tuple[int | None, int | None]:
    if not isinstance(usage, Mapping):
        return None, None
    return _token(usage.get("input_tokens")), _token(usage.get("output_tokens"))


def _token(value: Any) -> int | None:
    return value if isinstance(value, int) and not isinstance(value, bool) else None

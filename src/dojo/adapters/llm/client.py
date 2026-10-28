"""One bounded JSON POST, with dojo's retry and error rules.

The HTTP stack is imported lazily so starting dojo does not pay for `httpx`. Every
transport failure, HTTP error or unreadable body becomes a typed `ChatError`; provider
text quoted in an error is truncated and has the API key redacted.
"""

import time
from collections.abc import Mapping
from typing import Any

lazy import httpx

from dojo.app.llm import ChatError

ATTEMPTS = 2
ERROR_TEXT_LIMIT = 240


def post_json(
    *,
    label: str,
    url: str,
    headers: Mapping[str, str],
    body: Mapping[str, Any],
    timeout: float,
    transport: httpx.BaseTransport | None,
    secret: str | None = None,
) -> Mapping[str, Any]:
    """Send one request; retry once on a network error or a 5xx answer."""
    with httpx.Client(transport=transport, timeout=timeout) as client:
        response = _exchange(client, label, url, headers, body, timeout, secret)
    return _payload(response, label, secret)


def elapsed_ms(started: float) -> int:
    """Whole milliseconds since a `time.monotonic()` reading."""
    return round((time.monotonic() - started) * 1000)


def _exchange(
    client: httpx.Client,
    label: str,
    url: str,
    headers: Mapping[str, str],
    body: Mapping[str, Any],
    timeout: float,
    secret: str | None,
) -> httpx.Response:
    for attempt in range(ATTEMPTS):
        last = attempt == ATTEMPTS - 1
        try:
            response = client.post(url, headers=headers, json=body)
        except httpx.TimeoutException:
            if not last:
                continue
            raise ChatError(f"{label} request timed out after {timeout:g}s", network=True) from None
        except httpx.HTTPError as exc:
            if not last:
                continue
            reason = _brief(f"{type(exc).__name__}: {exc}", secret)
            raise ChatError(f"{label} network error: {reason}", network=True) from None
        if response.status_code >= 500 and not last:
            continue
        if response.status_code >= 400:
            detail = _brief(response.text, secret)
            raise ChatError(
                f"{label} returned HTTP {response.status_code}: {detail}",
                status=response.status_code,
            )
        return response
    raise AssertionError("the attempt loop always returns or raises")


def _payload(response: httpx.Response, label: str, secret: str | None) -> Mapping[str, Any]:
    try:
        payload = response.json()
    except ValueError:
        detail = _brief(response.text, secret)
        raise ChatError(f"{label} returned malformed JSON: {detail}") from None
    if not isinstance(payload, Mapping):
        raise ChatError(f"{label} returned a JSON response that is not an object")
    return payload


def _brief(text: str, secret: str | None, limit: int = ERROR_TEXT_LIMIT) -> str:
    compact = " ".join(text.split())
    if secret:
        compact = compact.replace(secret, "[redacted]")
    if not compact:
        return "<empty body>"
    return compact if len(compact) <= limit else f"{compact[:limit]}..."

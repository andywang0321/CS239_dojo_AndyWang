"""The model gateway adapter: provider selection over the typed `Chat` port.

`build_chat` is the only constructor the composition root needs. The selected provider
chooses the wire, `settings.base_url` overrides the default host, and every request
carries its own model and timeout. `DOJO_API_KEY` is the sole key; the mock needs none.
`httpx` stays lazy until a live request is actually sent.
"""

import os
from collections.abc import Mapping

lazy import httpx

from dojo.adapters.llm.anthropic import AnthropicChat
from dojo.adapters.llm.mock import MockChat
from dojo.adapters.llm.openai_compatible import OpenAICompatibleChat
from dojo.adapters.llm.providers import MOCK_PROVIDER, provider_for, resolve_key
from dojo.app.llm import Chat
from dojo.domain.settings import Settings

__all__ = ["MockChat", "build_chat"]


def build_chat(
    settings: Settings,
    env: Mapping[str, str] | None = None,
    transport: httpx.BaseTransport | None = None,
) -> Chat:
    """The gateway for ``settings.provider``; mock needs neither key nor transport."""
    name = settings.provider.strip().lower()
    if name == MOCK_PROVIDER:
        return MockChat()
    provider = provider_for(name)
    key = resolve_key(os.environ if env is None else env)
    base_url = (settings.base_url or provider.base_url).strip().rstrip("/")
    if provider.wire == "anthropic":
        return AnthropicChat(
            provider=provider,
            key=key,
            base_url=base_url,
            transport=transport,
        )
    return OpenAICompatibleChat(
        provider=provider,
        key=key,
        base_url=base_url,
        transport=transport,
    )

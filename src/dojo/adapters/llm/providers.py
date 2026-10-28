"""The providers dojo can talk to, as data.

A provider is a name, a wire shape, a default base URL and the environment variable that
holds its key. The key itself is read where the gateway is built; it never lives in the
settings file or in this table.
"""

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Literal

from dojo.app.llm import ChatError

type Wire = Literal["openai", "anthropic"]


@dataclass(frozen=True, slots=True)
class Provider:
    name: str
    wire: Wire
    base_url: str
    key_env: str


PROVIDERS: Mapping[str, Provider] = {
    "deepseek": Provider(
        name="deepseek",
        wire="openai",
        base_url="https://api.deepseek.com",
        key_env="DEEPSEEK_API_KEY",
    ),
    "openai": Provider(
        name="openai",
        wire="openai",
        base_url="https://api.openai.com/v1",
        key_env="OPENAI_API_KEY",
    ),
    "anthropic": Provider(
        name="anthropic",
        wire="anthropic",
        base_url="https://api.anthropic.com",
        key_env="ANTHROPIC_API_KEY",
    ),
}

MOCK_PROVIDER = "mock"


def provider_for(name: str) -> Provider:
    """The named provider, or a typed failure that names the valid choices."""
    provider = PROVIDERS.get(name.strip().lower())
    if provider is None:
        known = ", ".join(sorted((*PROVIDERS, MOCK_PROVIDER)))
        raise ChatError(f"unknown LLM provider {name!r}; choose one of: {known}")
    return provider


def resolve_key(provider: Provider, env: Mapping[str, str]) -> str:
    """The provider's key from ``env``; a missing key is a typed gateway failure."""
    key = env.get(provider.key_env, "").strip()
    if not key:
        raise ChatError(
            f"{provider.key_env} is not set; export it or set [llm] provider = "
            f"{MOCK_PROVIDER!r} to run offline"
        )
    return key

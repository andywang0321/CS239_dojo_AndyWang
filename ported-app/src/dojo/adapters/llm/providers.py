"""The providers dojo can talk to, as data.

A provider is a name, a wire shape, a default base URL and the model a fresh setup starts
with. There is one key for the whole engine, `DOJO_API_KEY`: whose key it is depends on
the global provider setting, never on a per-curriculum or per-provider variable. The key
is read where the gateway is built; it never lives in the settings file or in this table.
"""

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Literal

from dojo.app.llm import ChatError

type Wire = Literal["openai", "anthropic"]
API_KEY_ENV = "DOJO_API_KEY"


@dataclass(frozen=True, slots=True)
class Provider:
    name: str
    wire: Wire
    base_url: str
    default_model: str


PROVIDERS: Mapping[str, Provider] = {
    "deepseek": Provider(
        name="deepseek",
        wire="openai",
        base_url="https://api.deepseek.com",
        default_model="deepseek-chat",
    ),
    "openai": Provider(
        name="openai",
        wire="openai",
        base_url="https://api.openai.com/v1",
        default_model="gpt-4.1-mini",
    ),
    "anthropic": Provider(
        name="anthropic",
        wire="anthropic",
        base_url="https://api.anthropic.com",
        default_model="claude-sonnet-4-5",
    ),
}

MOCK_PROVIDER = "mock"
MOCK_DEFAULT_MODEL = "mock"


def provider_for(name: str) -> Provider:
    """The named provider, or a typed failure that names the valid choices."""
    provider = PROVIDERS.get(name.strip().lower())
    if provider is None:
        known = ", ".join(sorted((*PROVIDERS, MOCK_PROVIDER)))
        raise ChatError(f"unknown LLM provider {name!r}; choose one of: {known}")
    return provider


def default_model_for(name: str) -> str | None:
    """The model a fresh setup starts with, mock included; `None` for an unknown name."""
    normalized = name.strip().lower()
    if normalized == MOCK_PROVIDER:
        return MOCK_DEFAULT_MODEL
    provider = PROVIDERS.get(normalized)
    return provider.default_model if provider is not None else None


def resolve_key(env: Mapping[str, str]) -> str:
    """The one API key from ``env``; a missing key is a typed gateway failure."""
    key = env.get(API_KEY_ENV, "").strip()
    if not key:
        raise ChatError(
            f"{API_KEY_ENV} is not set; export it or set [llm] provider = "
            f"{MOCK_PROVIDER!r} to run offline"
        )
    return key

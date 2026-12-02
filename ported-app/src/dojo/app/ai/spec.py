"""Resolve a curriculum capability into the system prompt, model and hint policy.

Resolution reads files (prompts, hint policy) and nothing else: it never builds a
provider or touches the network. A capability the phase cannot run raises
`AgentUnavailable`, a value the session can degrade on.
"""

import tomllib
from dataclasses import dataclass
from pathlib import Path

from dojo.app.ai.defaults import DEFAULT_PROMPTS
from dojo.domain.ai import Purpose
from dojo.domain.catalog import Capability, Curriculum
from dojo.domain.hints import DEFAULT_HINT_POLICY, HintPolicy, HintPolicyError, parse_policy
from dojo.domain.settings import Settings
from dojo.protocol.paths import PathProblem, resolve_inside

_PURPOSES: dict[str, Purpose] = {
    "assist": "tutor",
    "instruct": "teacher",
    "review": "reviewer",
    "audit": "auditor",
}
_LLM_IMPLS = frozenset({"llm", "default"})


class AgentUnavailable(Exception):
    """A capability cannot run in this phase; the session degrades instead of crashing."""


@dataclass(frozen=True, slots=True)
class AgentSpec:
    """What one role needs: prompt, model, purpose and (for the tutor) a hint policy."""

    capability: str
    purpose: Purpose
    system: str
    model: str
    hint_policy: HintPolicy | None
    json: bool | None = None


def resolve_spec(curriculum: Curriculum, capability_name: str, settings: Settings) -> AgentSpec:
    """Resolve `capability_name` (assist, instruct, review, audit) for a curriculum."""
    purpose = _PURPOSES.get(capability_name)
    if purpose is None:
        known = ", ".join(sorted(_PURPOSES))
        raise AgentUnavailable(f"unknown capability {capability_name!r}; expected one of {known}")
    capability = curriculum.capabilities.get(capability_name)
    if capability is not None and capability.impl not in _LLM_IMPLS:
        raise AgentUnavailable(
            f"capability {capability_name!r} uses {capability.impl!r}, "
            "which is not available in this phase"
        )
    return AgentSpec(
        capability=capability_name,
        purpose=purpose,
        system=_system(curriculum, capability, purpose),
        model=_model(capability, purpose, settings),
        hint_policy=_hint_policy(curriculum, capability) if purpose == "tutor" else None,
    )


def _system(curriculum: Curriculum, capability: Capability | None, purpose: Purpose) -> str:
    if capability is None or capability.prompt is None:
        return DEFAULT_PROMPTS[purpose]
    return _read_text(curriculum.root, capability.prompt, "prompt")


def _hint_policy(curriculum: Curriculum, capability: Capability | None) -> HintPolicy:
    if capability is None or capability.hint_policy is None:
        return DEFAULT_HINT_POLICY
    text = _read_text(curriculum.root, capability.hint_policy, "hint policy")
    try:
        return parse_policy(tomllib.loads(text))
    except (tomllib.TOMLDecodeError, HintPolicyError) as exc:
        declared = capability.hint_policy
        raise AgentUnavailable(f"hint policy {declared!r} is invalid: {exc}") from None


def _model(capability: Capability | None, purpose: Purpose, settings: Settings) -> str:
    key = capability.model if capability is not None and capability.model is not None else purpose
    return settings.models.get(key, settings.model)


def _read_text(root: Path, declared: str, label: str) -> str:
    path = _resolve(root, declared, label)
    try:
        text = path.read_text(encoding="utf-8").strip()
    except (OSError, UnicodeDecodeError) as exc:
        raise AgentUnavailable(f"{label} {declared!r} cannot be read: {exc}") from None
    if not text:
        raise AgentUnavailable(f"{label} {declared!r} is empty")
    return text


def _resolve(root: Path, declared: str, label: str) -> Path:
    try:
        return resolve_inside(root, declared)
    except PathProblem as exc:
        raise AgentUnavailable(f"{label} {declared!r} is invalid: {exc}") from None

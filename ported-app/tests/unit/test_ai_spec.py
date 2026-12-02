"""Capability resolution: generic defaults, manifest overrides and typed unavailability."""

from pathlib import Path

import pytest

from dojo.app.ai.defaults import DEFAULT_PROMPTS
from dojo.app.ai.spec import AgentUnavailable, resolve_spec
from dojo.domain.ai import Purpose
from dojo.domain.catalog import Capability, CapabilityImpl, Curriculum, Display
from dojo.domain.hints import DEFAULT_HINT_POLICY
from dojo.domain.settings import Settings

HINTS = """
reset_markers = ["stuck"]

[[level]]
name = "articulate"
may = "Ask what they tried."
"""


def _curriculum(root: Path, capabilities: dict[str, Capability] | None = None) -> Curriculum:
    return Curriculum(
        id="example",
        title="Example",
        version="0.1.0",
        source="local",
        license="CC0-1.0",
        root=root,
        manifest_hash="0" * 64,
        topics=(),
        items=(),
        evaluators=(),
        display=Display(topic="Module", item="Exercise", outline="Path"),
        server=None,
        capabilities=capabilities or {},
        contracts=(),
    )


def _write(root: Path, relative: str, text: str) -> None:
    path = root / relative
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


@pytest.mark.parametrize(
    ("name", "purpose"),
    [("assist", "tutor"), ("instruct", "teacher"), ("review", "reviewer"), ("audit", "auditor")],
)
def test_an_absent_capability_uses_the_generic_default(
    tmp_path: Path, name: str, purpose: Purpose
) -> None:
    settings = Settings(model="fallback-model", models={purpose: "role-model"})

    spec = resolve_spec(_curriculum(tmp_path), name, settings)

    assert spec.capability == name
    assert spec.purpose == purpose
    assert spec.system == DEFAULT_PROMPTS[purpose]
    assert spec.model == "role-model"
    assert spec.hint_policy is (DEFAULT_HINT_POLICY if purpose == "tutor" else None)


def test_a_manifest_capability_supplies_the_prompt_model_and_policy(tmp_path: Path) -> None:
    _write(tmp_path, "prompts/tutor.md", "  A custom tutor prompt.  \n")
    _write(tmp_path, "policies/hints.toml", HINTS)
    capabilities = {
        "assist": Capability(
            impl="llm",
            prompt="prompts/tutor.md",
            model="standard",
            hint_policy="policies/hints.toml",
        )
    }
    settings = Settings(model="fallback-model", models={"standard": "vendor-standard"})

    spec = resolve_spec(_curriculum(tmp_path, capabilities), "assist", settings)

    assert spec.system == "A custom tutor prompt."
    assert spec.model == "vendor-standard"
    assert spec.hint_policy is not None
    assert [level.name for level in spec.hint_policy.levels] == ["articulate"]
    assert spec.hint_policy.reset_markers == ("stuck",)


def test_the_model_key_defaults_to_the_purpose_name(tmp_path: Path) -> None:
    settings = Settings(model="fallback-model", models={"tutor": "tutor-model"})

    spec = resolve_spec(_curriculum(tmp_path), "assist", settings)

    assert spec.model == "tutor-model"


def test_an_unknown_model_key_falls_back_to_the_settings_model(tmp_path: Path) -> None:
    settings = Settings(model="fallback-model", models={"tutor": "tutor-model"})
    capabilities = {"assist": Capability(impl="llm", prompt="prompts/tutor.md", model="unknown")}
    _write(tmp_path, "prompts/tutor.md", "A prompt.\n")

    spec = resolve_spec(_curriculum(tmp_path, capabilities), "assist", settings)

    assert spec.model == "fallback-model"


def test_an_empty_models_table_uses_the_global_model(tmp_path: Path) -> None:
    settings = Settings(model="provider-default-model")

    spec = resolve_spec(_curriculum(tmp_path), "assist", settings)

    assert settings.models == {}
    assert spec.model == "provider-default-model"


def test_a_default_implementation_uses_the_generic_prompt(tmp_path: Path) -> None:
    capabilities = {"instruct": Capability(impl="default")}

    spec = resolve_spec(_curriculum(tmp_path, capabilities), "instruct", Settings())

    assert spec.system == DEFAULT_PROMPTS["teacher"]
    assert spec.hint_policy is None


@pytest.mark.parametrize("impl", ["mcp", "a2a"])
def test_non_llm_implementations_are_unavailable(tmp_path: Path, impl: CapabilityImpl) -> None:
    capabilities = {"assist": Capability(impl=impl)}

    with pytest.raises(AgentUnavailable, match="not available in this phase"):
        resolve_spec(_curriculum(tmp_path, capabilities), "assist", Settings())


def test_an_unknown_capability_is_unavailable(tmp_path: Path) -> None:
    with pytest.raises(AgentUnavailable, match="unknown capability 'grade'"):
        resolve_spec(_curriculum(tmp_path), "grade", Settings())


def test_a_missing_prompt_is_unavailable(tmp_path: Path) -> None:
    capabilities = {"assist": Capability(impl="llm", prompt="prompts/missing.md")}

    with pytest.raises(AgentUnavailable, match="cannot be read"):
        resolve_spec(_curriculum(tmp_path, capabilities), "assist", Settings())


def test_an_empty_prompt_is_unavailable(tmp_path: Path) -> None:
    _write(tmp_path, "prompts/tutor.md", " \n")
    capabilities = {"assist": Capability(impl="llm", prompt="prompts/tutor.md")}

    with pytest.raises(AgentUnavailable, match="is empty"):
        resolve_spec(_curriculum(tmp_path, capabilities), "assist", Settings())


def test_a_prompt_outside_the_curriculum_is_unavailable(tmp_path: Path) -> None:
    root = tmp_path / "curriculum"
    root.mkdir()
    (tmp_path / "outside.md").write_text("nope", encoding="utf-8")
    capabilities = {"assist": Capability(impl="llm", prompt="../outside.md")}

    with pytest.raises(AgentUnavailable, match="escapes"):
        resolve_spec(_curriculum(root, capabilities), "assist", Settings())


def test_a_missing_hint_policy_is_unavailable(tmp_path: Path) -> None:
    capabilities = {"assist": Capability(impl="llm", hint_policy="policies/hints.toml")}

    with pytest.raises(AgentUnavailable, match=r"hint policy .* cannot be read"):
        resolve_spec(_curriculum(tmp_path, capabilities), "assist", Settings())


def test_a_malformed_hint_policy_is_unavailable(tmp_path: Path) -> None:
    _write(tmp_path, "policies/hints.toml", "level = []\n")
    capabilities = {"assist": Capability(impl="llm", hint_policy="policies/hints.toml")}

    with pytest.raises(AgentUnavailable, match=r"hint policy .* is invalid"):
        resolve_spec(_curriculum(tmp_path, capabilities), "assist", Settings())


def test_the_default_prompts_state_the_engine_boundaries() -> None:
    assert "Never solve the exercise" in DEFAULT_PROMPTS["tutor"]
    assert "current hint level" in DEFAULT_PROMPTS["tutor"]
    assert "never see the item statement" in DEFAULT_PROMPTS["teacher"]
    assert "strict JSON" in DEFAULT_PROMPTS["auditor"]
    assert "strict JSON" in DEFAULT_PROMPTS["reviewer"]

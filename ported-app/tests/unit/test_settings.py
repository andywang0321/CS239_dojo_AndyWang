"""Settings TOML: defaults, provider models, curricula tables, errors and round-trip."""

import tomllib
from dataclasses import replace
from datetime import date
from pathlib import Path

import pytest

from dojo.adapters.toml_settings import SettingsFileError, TomlSettingsStore
from dojo.domain.settings import DEFAULT_SETTINGS, Settings


def test_a_missing_file_loads_the_defaults(tmp_path: Path) -> None:
    store = TomlSettingsStore(tmp_path / "config" / "settings.toml")

    assert store.path() == tmp_path / "config" / "settings.toml"
    assert store.load() == DEFAULT_SETTINGS


def test_the_defaults_have_no_role_models_and_no_curricula() -> None:
    assert DEFAULT_SETTINGS.models == {}
    assert DEFAULT_SETTINGS.curricula == {}


def test_saving_then_loading_round_trips_every_field(tmp_path: Path) -> None:
    store = TomlSettingsStore(tmp_path / "settings.toml")
    settings = Settings(
        editor="code --wait",
        provider="openai",
        model="gpt-5",
        base_url="http://localhost:8080/v1",
        models={"tutor": "gpt-5-mini", "reviewer": "gpt-5"},
        curricula={
            "neetcode-150": {
                "name": "NeetCode 150",
                "released": date(2026, 10, 27),
                "reviewer": {
                    "model": "gpt-5-mini",
                    "enabled": True,
                    "budget": 3,
                    "threshold": 0.75,
                    "tags": ["review", "private"],
                    "note": 'say "hello" — ☃',
                },
            },
            "a.b": {"nested": {"key": "value"}},
        },
        active_curriculum="example",
        warmup_budget=4,
    )

    store.save(settings)

    assert store.load() == settings


def test_save_writes_valid_toml_with_the_expected_tables(tmp_path: Path) -> None:
    path = tmp_path / "settings.toml"
    settings = replace(DEFAULT_SETTINGS, editor="vim", active_curriculum="example")

    TomlSettingsStore(path).save(settings)

    text = path.read_text(encoding="utf-8")
    document = tomllib.loads(text)
    assert document["editor"] == {"command": "vim"}
    assert document["llm"] == {"provider": "deepseek", "model": "deepseek-chat"}
    assert document["models"] == {}
    assert document["study"] == {"curriculum": "example", "warmup_budget": 2}
    assert "# base_url" in text
    assert "api_key" not in text


def test_the_base_url_is_saved_and_loaded(tmp_path: Path) -> None:
    path = tmp_path / "settings.toml"
    settings = replace(DEFAULT_SETTINGS, base_url="http://localhost:1234/v1")

    TomlSettingsStore(path).save(settings)

    text = path.read_text(encoding="utf-8")
    assert 'base_url = "http://localhost:1234/v1"' in text
    assert tomllib.loads(text)["llm"]["base_url"] == "http://localhost:1234/v1"
    assert TomlSettingsStore(path).load() == settings


def test_load_merges_partial_files_over_the_defaults(tmp_path: Path) -> None:
    path = tmp_path / "settings.toml"
    path.write_text(
        '[llm]\nprovider = "openai"\nbase_url = "https://example.test/v1"\n\n'
        "[study]\nwarmup_budget = 5\n",
        encoding="utf-8",
    )

    settings = TomlSettingsStore(path).load()

    assert settings.provider == "openai"
    assert settings.model == "gpt-4.1-mini"
    assert settings.base_url == "https://example.test/v1"
    assert settings.models == {}
    assert settings.curricula == {}
    assert settings.warmup_budget == 5
    assert settings.active_curriculum is None
    assert settings.editor is None


def test_models_hold_only_the_explicit_role_overrides(tmp_path: Path) -> None:
    path = tmp_path / "settings.toml"
    path.write_text('[models]\ntutor = "tiny"\n', encoding="utf-8")

    settings = TomlSettingsStore(path).load()

    assert settings.models == {"tutor": "tiny"}
    assert settings.model == DEFAULT_SETTINGS.model


@pytest.mark.parametrize(
    ("provider", "model"),
    [
        ("deepseek", "deepseek-chat"),
        ("openai", "gpt-4.1-mini"),
        ("anthropic", "claude-sonnet-4-5"),
        ("mock", "mock"),
    ],
)
def test_a_missing_model_uses_the_selected_providers_default(
    tmp_path: Path, provider: str, model: str
) -> None:
    path = tmp_path / "settings.toml"
    path.write_text(f'[llm]\nprovider = "{provider}"\n', encoding="utf-8")

    assert TomlSettingsStore(path).load().model == model


def test_an_explicit_model_wins_over_the_provider_default(tmp_path: Path) -> None:
    path = tmp_path / "settings.toml"
    path.write_text('[llm]\nprovider = "openai"\nmodel = "gpt-5"\n', encoding="utf-8")

    assert TomlSettingsStore(path).load().model == "gpt-5"


def test_an_unknown_provider_still_loads_with_the_global_model(tmp_path: Path) -> None:
    path = tmp_path / "settings.toml"
    path.write_text('[llm]\nprovider = "nope"\n', encoding="utf-8")

    assert TomlSettingsStore(path).load().model == DEFAULT_SETTINGS.model


def test_curricula_tables_load_from_a_hand_written_file(tmp_path: Path) -> None:
    path = tmp_path / "settings.toml"
    path.write_text(
        '[llm]\nprovider = "mock"\n\n'
        '[curricula.neetcode-150]\nname = "NeetCode 150"\n\n'
        '[curricula.neetcode-150.reviewer]\nmodel = "claude-sonnet-4-5"\nstrict = true\n',
        encoding="utf-8",
    )

    curricula = TomlSettingsStore(path).load().curricula

    assert curricula == {
        "neetcode-150": {
            "name": "NeetCode 150",
            "reviewer": {"model": "claude-sonnet-4-5", "strict": True},
        }
    }


def test_a_scalar_curricula_entry_is_a_typed_error(tmp_path: Path) -> None:
    path = tmp_path / "settings.toml"
    path.write_text('[curricula]\nfoo = "bar"\n', encoding="utf-8")

    with pytest.raises(SettingsFileError, match=r"curricula\.foo must be a table"):
        TomlSettingsStore(path).load()


def test_an_unrepresentable_curricula_value_is_a_typed_error(tmp_path: Path) -> None:
    path = tmp_path / "settings.toml"
    settings = replace(DEFAULT_SETTINGS, curricula={"foo": {"bad": None}})

    with pytest.raises(SettingsFileError, match="cannot save NoneType"):
        TomlSettingsStore(path).save(settings)


def test_the_first_run_template_comments_out_the_editor_command(tmp_path: Path) -> None:
    path = tmp_path / "settings.toml"

    TomlSettingsStore(path).save(DEFAULT_SETTINGS)

    text = path.read_text(encoding="utf-8")
    assert "[editor]" in text
    assert '# command = "code --wait"' in text
    assert "DOJO_EDITOR" in text
    assert "# base_url" in text
    assert "DOJO_API_KEY" in text
    assert "DEEPSEEK_API_KEY" not in text
    assert "OPENAI_API_KEY" not in text
    assert "ANTHROPIC_API_KEY" not in text
    assert "# [curricula.neetcode-150.reviewer]" in text
    document = tomllib.loads(text)
    assert document["editor"] == {}
    assert document["llm"] == {"provider": "deepseek", "model": "deepseek-chat"}
    assert document["models"] == {}
    assert "curriculum" not in document["study"]
    assert "curricula" not in document
    assert TomlSettingsStore(path).load() == DEFAULT_SETTINGS


def test_invalid_toml_is_a_typed_error(tmp_path: Path) -> None:
    path = tmp_path / "settings.toml"
    path.write_text("this is not toml [[[", encoding="utf-8")

    with pytest.raises(SettingsFileError, match="invalid TOML"):
        TomlSettingsStore(path).load()


def test_a_wrong_value_type_is_a_typed_error(tmp_path: Path) -> None:
    path = tmp_path / "settings.toml"
    path.write_text("[llm]\nprovider = 5\n", encoding="utf-8")

    with pytest.raises(SettingsFileError, match=r"llm\.provider"):
        TomlSettingsStore(path).load()


def test_a_wrong_base_url_type_is_a_typed_error(tmp_path: Path) -> None:
    path = tmp_path / "settings.toml"
    path.write_text("[llm]\nbase_url = 5\n", encoding="utf-8")

    with pytest.raises(SettingsFileError, match=r"llm\.base_url"):
        TomlSettingsStore(path).load()

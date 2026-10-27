"""Settings TOML: defaults, partial merge, typed errors and a lossless round-trip."""

import tomllib
from dataclasses import replace
from pathlib import Path

import pytest

from dojo.adapters.toml_settings import SettingsFileError, TomlSettingsStore
from dojo.domain.settings import DEFAULT_SETTINGS, Settings


def test_a_missing_file_loads_the_defaults(tmp_path: Path) -> None:
    store = TomlSettingsStore(tmp_path / "config" / "settings.toml")

    assert store.path() == tmp_path / "config" / "settings.toml"
    assert store.load() == DEFAULT_SETTINGS


def test_saving_then_loading_round_trips_every_field(tmp_path: Path) -> None:
    store = TomlSettingsStore(tmp_path / "settings.toml")
    settings = Settings(
        editor="code --wait",
        provider="openai",
        model="gpt-5",
        models={**DEFAULT_SETTINGS.models, "tutor": "gpt-5-mini", "reviewer": "gpt-5"},
        active_curriculum="example",
        warmup_budget=4,
    )

    store.save(settings)

    assert store.load() == settings


def test_save_writes_valid_toml_with_the_expected_tables(tmp_path: Path) -> None:
    path = tmp_path / "settings.toml"
    settings = replace(DEFAULT_SETTINGS, editor="vim", active_curriculum="example")

    TomlSettingsStore(path).save(settings)

    document = tomllib.loads(path.read_text(encoding="utf-8"))
    assert document["editor"] == {"command": "vim"}
    assert document["llm"] == {"provider": "deepseek", "model": "deepseek-chat"}
    assert document["models"]["tutor"] == "deepseek-chat"
    assert document["study"] == {"curriculum": "example", "warmup_budget": 2}
    assert "api_key" not in path.read_text(encoding="utf-8")


def test_load_merges_partial_files_over_the_defaults(tmp_path: Path) -> None:
    path = tmp_path / "settings.toml"
    path.write_text('[llm]\nprovider = "openai"\n\n[study]\nwarmup_budget = 5\n', encoding="utf-8")

    settings = TomlSettingsStore(path).load()

    assert settings.provider == "openai"
    assert settings.model == DEFAULT_SETTINGS.model
    assert settings.models == DEFAULT_SETTINGS.models
    assert settings.warmup_budget == 5
    assert settings.active_curriculum is None
    assert settings.editor is None


def test_the_first_run_template_comments_out_the_editor_command(tmp_path: Path) -> None:
    path = tmp_path / "settings.toml"

    TomlSettingsStore(path).save(DEFAULT_SETTINGS)

    text = path.read_text(encoding="utf-8")
    assert "[editor]" in text
    assert '# command = "code --wait"' in text
    assert "$VISUAL / $EDITOR" in text
    document = tomllib.loads(text)
    assert document["editor"] == {}
    assert "curriculum" not in document["study"]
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

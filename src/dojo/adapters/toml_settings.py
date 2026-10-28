"""Read and write ``settings.toml``.

``tomllib`` reads TOML but does not write it, so rendering is explicit here. API keys
never belong in this file; the environment owns them. Every missing value falls back to
`DEFAULT_SETTINGS`, and a malformed file raises a typed error the CLI reports.
"""

import json
import re
import tomllib
from collections.abc import Mapping
from dataclasses import replace
from pathlib import Path
from typing import Any

from dojo.domain.settings import DEFAULT_SETTINGS, Settings

_BARE_KEY = re.compile(r"[A-Za-z0-9_-]+")


class SettingsFileError(Exception):
    """The settings file cannot be read or does not have dojo's shape."""


class TomlSettingsStore:
    def __init__(self, path: Path) -> None:
        self._path = path

    def path(self) -> Path:
        return self._path

    def load(self) -> Settings:
        if not self._path.exists():
            return DEFAULT_SETTINGS
        try:
            source = self._path.read_text(encoding="utf-8")
        except OSError as exc:
            raise SettingsFileError(f"cannot read {self._path}: {exc}") from None
        try:
            document = tomllib.loads(source)
        except tomllib.TOMLDecodeError as exc:
            raise SettingsFileError(f"invalid TOML in {self._path}: {exc}") from None
        return _settings_from(document)

    def save(self, settings: Settings) -> None:
        self._path.parent.mkdir(parents=True, exist_ok=True)
        self._path.write_text(_render(settings), encoding="utf-8")


def _settings_from(document: Mapping[str, Any]) -> Settings:
    editor = _table(document, "editor")
    llm = _table(document, "llm")
    study = _table(document, "study")
    return replace(
        DEFAULT_SETTINGS,
        editor=_string(editor, "command", "editor.command"),
        provider=_string(llm, "provider", "llm.provider") or DEFAULT_SETTINGS.provider,
        model=_string(llm, "model", "llm.model") or DEFAULT_SETTINGS.model,
        base_url=_string(llm, "base_url", "llm.base_url"),
        models={**DEFAULT_SETTINGS.models, **_string_map(document, "models")},
        active_curriculum=_string(study, "curriculum", "study.curriculum"),
        warmup_budget=_integer(study, "warmup_budget", "study.warmup_budget"),
    )


def _table(document: Mapping[str, Any], name: str) -> Mapping[str, Any]:
    value = document.get(name)
    if value is None:
        return {}
    if not isinstance(value, dict):
        raise SettingsFileError(f"{name} must be a table")
    return value


def _string(table: Mapping[str, Any], key: str, locator: str) -> str | None:
    value = table.get(key)
    if value is None:
        return None
    if not isinstance(value, str) or not value:
        raise SettingsFileError(f"{locator} must be a non-empty string")
    return value


def _string_map(document: Mapping[str, Any], name: str) -> Mapping[str, str]:
    table = _table(document, name)
    for key, value in table.items():
        if not isinstance(value, str) or not value:
            raise SettingsFileError(f"{name}.{key} must be a non-empty string")
    return dict(table)


def _integer(table: Mapping[str, Any], key: str, locator: str) -> int:
    value = table.get(key)
    if value is None:
        return DEFAULT_SETTINGS.warmup_budget
    if not isinstance(value, int) or isinstance(value, bool):
        raise SettingsFileError(f"{locator} must be an integer")
    return value


def _render(settings: Settings) -> str:
    lines = [
        "# dojo settings. API keys stay in the environment, never in this file.",
        "# providers: deepseek (DEEPSEEK_API_KEY), openai (OPENAI_API_KEY),",
        "# anthropic (ANTHROPIC_API_KEY), mock (offline, no key).",
        "",
        "[editor]",
    ]
    if settings.editor is not None:
        lines.append(f"command = {_string_literal(settings.editor)}")
    else:
        lines.append('# command = "code --wait"   # defaults to $VISUAL / $EDITOR')
    lines += [
        "",
        "[llm]",
        f"provider = {_string_literal(settings.provider)}",
        f"model = {_string_literal(settings.model)}",
    ]
    if settings.base_url is not None:
        lines.append(f"base_url = {_string_literal(settings.base_url)}")
    else:
        lines.append(
            '# base_url = "http://localhost:8080/v1"   # optional; override for a local server'
        )
    lines += [
        "",
        "[models]",
    ]
    lines += [f"{_key(role)} = {_string_literal(model)}" for role, model in settings.models.items()]
    lines += ["", "[study]"]
    if settings.active_curriculum is not None:
        lines.append(f"curriculum = {_string_literal(settings.active_curriculum)}")
    lines += [f"warmup_budget = {settings.warmup_budget}", ""]
    return "\n".join(lines)


def _string_literal(value: str) -> str:
    return json.dumps(value, ensure_ascii=False)


def _key(name: str) -> str:
    return name if _BARE_KEY.fullmatch(name) else _string_literal(name)

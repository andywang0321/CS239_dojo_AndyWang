"""Read and write ``settings.toml``.

``tomllib`` reads TOML but does not write it, so rendering is explicit here. API keys
never belong in this file; the environment owns them. Every missing value falls back to
`DEFAULT_SETTINGS`, except the model, which falls back to the selected provider's default
when ``[llm].model`` is absent. ``[curricula.<id>]`` tables are preserved without
interpretation so a curriculum's own A2A reviewer can read them from the same file.
"""

import json
import os
import re
import tempfile
import tomllib
from collections.abc import Mapping
from dataclasses import replace
from datetime import date, datetime, time
from pathlib import Path
from typing import Any

from dojo.adapters.llm.providers import default_model_for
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
        text = _render(settings)
        self._path.parent.mkdir(parents=True, exist_ok=True)
        _write_atomic(self._path, text)


def _write_atomic(path: Path, text: str) -> None:
    """Write ``text`` beside ``path`` and replace it in one step.

    A failed render, write or replace leaves the previous file and no temporary file.
    """
    descriptor, temporary = tempfile.mkstemp(
        dir=path.parent, prefix=f".{path.name}.", suffix=".tmp"
    )
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8") as file:
            file.write(text)
            file.flush()
            os.fsync(file.fileno())
        os.replace(temporary, path)
    except BaseException:
        Path(temporary).unlink(missing_ok=True)
        raise


def _settings_from(document: Mapping[str, Any]) -> Settings:
    editor = _table(document, "editor")
    llm = _table(document, "llm")
    study = _table(document, "study")
    provider = _string(llm, "provider", "llm.provider") or DEFAULT_SETTINGS.provider
    return replace(
        DEFAULT_SETTINGS,
        editor=_string(editor, "command", "editor.command"),
        provider=provider,
        model=_string(llm, "model", "llm.model") or _default_model(provider),
        base_url=_string(llm, "base_url", "llm.base_url"),
        models=_string_map(document, "models"),
        curricula=_curricula(document),
        active_curriculum=_string(study, "curriculum", "study.curriculum"),
        warmup_budget=_integer(study, "warmup_budget", "study.warmup_budget"),
    )


def _default_model(provider: str) -> str:
    return default_model_for(provider) or DEFAULT_SETTINGS.model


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


def _curricula(document: Mapping[str, Any]) -> Mapping[str, Mapping[str, object]]:
    table = _table(document, "curricula")
    curricula: dict[str, Mapping[str, object]] = {}
    for curriculum_id, value in table.items():
        if not isinstance(value, dict):
            raise SettingsFileError(f"curricula.{curriculum_id} must be a table")
        curricula[curriculum_id] = value
    return curricula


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
        "# One provider for every curriculum: deepseek, openai, anthropic",
        "# (key: export DOJO_API_KEY=...) or mock (offline, no key).",
        "",
        "[editor]",
    ]
    if settings.editor is not None:
        lines.append(f"command = {_string_literal(settings.editor)}")
    else:
        lines.append('# command = "code --wait"   # or export DOJO_EDITOR for one shell')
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
        "# Optional per-role model overrides; each falls back to [llm].model.",
        "[models]",
    ]
    lines += [f"{_key(role)} = {_string_literal(model)}" for role, model in settings.models.items()]
    lines += ["", "[study]"]
    if settings.active_curriculum is not None:
        lines.append(f"curriculum = {_string_literal(settings.active_curriculum)}")
    lines += [f"warmup_budget = {settings.warmup_budget}"]
    if settings.curricula:
        lines.append("")
        lines.extend(_curricula_lines(settings.curricula))
    else:
        lines += [
            "",
            "# Per-curriculum settings are preserved for the curriculum's own agent.",
            "# [curricula.neetcode-150.reviewer]",
            '# model = "claude-sonnet-4-5"',
        ]
    lines.append("")
    return "\n".join(lines)


def _curricula_lines(curricula: Mapping[str, Mapping[str, object]]) -> list[str]:
    lines: list[str] = []
    for index, (curriculum_id, table) in enumerate(curricula.items()):
        if index:
            lines.append("")
        lines.extend(_table_lines(table, f"curricula.{_key(curriculum_id)}"))
    return lines


def _table_lines(table: Mapping[str, object], path: str) -> list[str]:
    lines = [f"[{path}]"]
    children: list[tuple[str, Mapping[str, object]]] = []
    for key, value in table.items():
        if isinstance(value, Mapping):
            children.append((key, value))
        else:
            lines.append(f"{_key(key)} = {_value_literal(value)}")
    for key, child in children:
        lines.append("")
        lines.extend(_table_lines(child, f"{path}.{_key(key)}"))
    return lines


def _value_literal(value: object) -> str:
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, int):
        return str(value)
    if isinstance(value, float):
        return repr(value)
    if isinstance(value, str):
        return _string_literal(value)
    if isinstance(value, datetime):
        return value.isoformat()
    if isinstance(value, (date, time)):
        return value.isoformat()
    if isinstance(value, Mapping):
        items = ", ".join(f"{_key(key)} = {_value_literal(item)}" for key, item in value.items())
        return f"{{ {items} }}" if items else "{}"
    if isinstance(value, (list, tuple)):
        return "[" + ", ".join(_value_literal(item) for item in value) + "]"
    raise SettingsFileError(f"cannot save {type(value).__name__} in settings.toml")


def _string_literal(value: str) -> str:
    return json.dumps(value, ensure_ascii=False)


def _key(name: str) -> str:
    return name if _BARE_KEY.fullmatch(name) else _string_literal(name)

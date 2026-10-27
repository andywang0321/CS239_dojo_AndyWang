"""The settings use case: make sure the file exists, then hand it to the editor."""

from dataclasses import dataclass
from pathlib import Path

from dojo.app.ports import Editor, SettingsStore
from dojo.domain.settings import Settings


@dataclass(frozen=True, slots=True)
class SettingsFile:
    path: Path
    created: bool


def ensure_settings_file(store: SettingsStore, settings: Settings) -> SettingsFile:
    path = store.path()
    if path.exists():
        return SettingsFile(path=path, created=False)
    store.save(settings)
    return SettingsFile(path=path, created=True)


def open_settings(store: SettingsStore, editor: Editor, settings: Settings) -> SettingsFile:
    file = ensure_settings_file(store, settings)
    editor.open(file.path)
    return file

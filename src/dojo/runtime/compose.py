"""The composition root: the one place concrete adapters are constructed."""

from collections.abc import Callable, Mapping
from dataclasses import dataclass

from dojo.adapters.editor import SystemEditor
from dojo.adapters.installer import GitInstaller
from dojo.adapters.sqlite import SqliteRepo, connect
from dojo.adapters.toml_settings import TomlSettingsStore
from dojo.app.ports import Editor, Installer, Repo, SettingsStore
from dojo.domain.settings import Settings
from dojo.runtime.config import Paths, paths_from_env


@dataclass(slots=True)
class Context:
    repo: Repo
    settings_store: SettingsStore
    settings: Settings
    installer: Installer
    editor: Editor
    close: Callable[[], None]


def build_context(env: Mapping[str, str] | None = None) -> Context:
    paths = paths_from_env(env)
    _create_directories(paths)
    connection = connect(paths.db_path)
    settings_store = TomlSettingsStore(paths.config_dir / "settings.toml")
    try:
        settings = settings_store.load()
    except BaseException:
        connection.close()
        raise
    return Context(
        repo=SqliteRepo(connection),
        settings_store=settings_store,
        settings=settings,
        installer=GitInstaller(paths.curricula_dir),
        editor=SystemEditor(settings.editor),
        close=connection.close,
    )


def _create_directories(paths: Paths) -> None:
    for directory in (paths.data_dir, paths.config_dir, paths.curricula_dir, paths.db_path.parent):
        directory.mkdir(parents=True, exist_ok=True)

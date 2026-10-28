"""The composition root: the one place concrete adapters are constructed."""

import sqlite3
from collections.abc import Callable, Mapping
from dataclasses import dataclass

from dojo.adapters.a2a import A2AClientAdapter
from dojo.adapters.agents import LocalAgentHost
from dojo.adapters.editor import SystemEditor
from dojo.adapters.installer import CurriculumInstaller
from dojo.adapters.llm import build_chat
from dojo.adapters.mcp import McpAssessor
from dojo.adapters.sqlite import SqliteRepo, connect
from dojo.adapters.toml_settings import SettingsFileError, TomlSettingsStore
from dojo.adapters.workspace import WorkbenchWorkspace
from dojo.app.a2a import A2AReviewer, AgentProbe
from dojo.app.llm import Chat, ChatError, ChatReply, ChatRequest
from dojo.app.ports import (
    AgentHost,
    Assessor,
    Editor,
    Installer,
    Repo,
    SettingsStore,
    ToolProbe,
    Workspace,
)
from dojo.domain.settings import DEFAULT_SETTINGS, Settings
from dojo.runtime.config import Paths, paths_from_env


@dataclass(slots=True)
class Context:
    repo: Repo
    settings_store: SettingsStore
    settings: Settings
    installer: Installer
    editor: Editor
    workspace: Workspace
    assessor: Assessor
    probe: ToolProbe
    agent_probe: AgentProbe
    agent_host: AgentHost
    a2a: A2AReviewer
    chat: Chat
    close: Callable[[], None]


class _UnavailableChat:
    """The gateway a session gets when no provider could be built.

    dojo still starts, checks and submits without a key; only an agent call reports the
    saved gateway failure, as the `ChatError` the use cases already handle.
    """

    def __init__(self, error: ChatError) -> None:
        self._error = error

    def complete(self, request: ChatRequest) -> ChatReply:
        raise self._error


def build_context(
    env: Mapping[str, str] | None = None, *, tolerate_settings_error: bool = False
) -> Context:
    """Open the database and all adapters.

    ``tolerate_settings_error`` exists for `dojo settings`: a malformed settings file must
    not lock the user out of the one command that can fix it. Every other command still
    fails loudly with `SettingsFileError`.
    """
    paths = paths_from_env(env)
    _create_directories(paths)
    connection = connect(paths.db_path)
    settings_store = TomlSettingsStore(paths.config_dir / "settings.toml")
    try:
        settings = settings_store.load()
    except SettingsFileError:
        if not tolerate_settings_error:
            connection.close()
            raise
        settings = DEFAULT_SETTINGS
    except BaseException:
        connection.close()
        raise
    mcp = McpAssessor()
    a2a = A2AClientAdapter()
    agent_host = LocalAgentHost(env)
    return Context(
        repo=SqliteRepo(connection),
        settings_store=settings_store,
        settings=settings,
        installer=CurriculumInstaller(paths.curricula_dir),
        editor=SystemEditor(settings.editor),
        workspace=WorkbenchWorkspace(paths.workbench_dir),
        assessor=mcp,
        probe=mcp,
        agent_probe=a2a,
        agent_host=agent_host,
        a2a=a2a,
        chat=_chat(settings),
        close=_close(connection, agent_host),
    )


def _chat(settings: Settings) -> Chat:
    try:
        return build_chat(settings)
    except ChatError as exc:
        return _UnavailableChat(exc)


def _create_directories(paths: Paths) -> None:
    for directory in (
        paths.data_dir,
        paths.config_dir,
        paths.curricula_dir,
        paths.db_path.parent,
        paths.workbench_dir,
    ):
        directory.mkdir(parents=True, exist_ok=True)


def _close(connection: sqlite3.Connection, agent_host: AgentHost) -> Callable[[], None]:
    def close() -> None:
        try:
            agent_host.stop()
        finally:
            connection.close()

    return close

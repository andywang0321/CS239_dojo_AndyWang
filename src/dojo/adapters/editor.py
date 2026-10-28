"""Launch the user's editor on a file, in argv form (never through a shell).

`DOJO_EDITOR` overrides `[editor].command` in settings.toml for one shell; the settings
command is the configured default. `$EDITOR` and `$VISUAL` are deliberately not read so
the command is dojo's own, predictable across shells and sessions. A missing or
unlaunchable editor raises `EditorUnavailable` so the caller can print the settings path
instead of a traceback.
"""

import os
import shlex
import subprocess
from collections.abc import Mapping
from pathlib import Path

DOJO_EDITOR_ENV = "DOJO_EDITOR"


class EditorUnavailable(Exception):
    """No editor is configured, or the configured editor cannot be launched."""


class SystemEditor:
    def __init__(self, command: str | None = None, env: Mapping[str, str] | None = None) -> None:
        self._command = command
        self._env = env

    def open(self, path: Path) -> None:
        argv = _argv(_override(self._env) or self._command)
        try:
            subprocess.run([*argv, str(path)], check=False)
        except FileNotFoundError:
            raise EditorUnavailable(f"editor {argv[0]!r} was not found") from None
        except OSError as exc:
            raise EditorUnavailable(f"cannot launch editor {argv[0]!r}: {exc}") from None


def _override(env: Mapping[str, str] | None) -> str | None:
    values = os.environ if env is None else env
    return values.get(DOJO_EDITOR_ENV, "").strip() or None


def _argv(command: str | None) -> list[str]:
    if not command:
        raise EditorUnavailable(
            "no editor configured; set [editor].command in settings.toml or export DOJO_EDITOR"
        )
    try:
        argv = shlex.split(command)
    except ValueError as exc:
        raise EditorUnavailable(f"invalid editor command {command!r}: {exc}") from None
    if not argv:
        raise EditorUnavailable("editor command is empty")
    return argv

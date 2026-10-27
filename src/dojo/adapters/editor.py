"""Launch the user's editor on a file, in argv form (never through a shell).

``$VISUAL`` wins over ``$EDITOR``; `[editor].command` in settings.toml wins over both.
A missing or unlaunchable editor raises `EditorUnavailable` so the caller can print the
settings path instead of a traceback.
"""

import os
import shlex
import subprocess
from collections.abc import Mapping
from pathlib import Path


class EditorUnavailable(Exception):
    """No editor is configured, or the configured editor cannot be launched."""


class SystemEditor:
    def __init__(self, command: str | None = None, env: Mapping[str, str] | None = None) -> None:
        self._command = command
        self._env = env

    def open(self, path: Path) -> None:
        argv = _argv(self._command or _environment_command(self._env))
        try:
            subprocess.run([*argv, str(path)], check=False)
        except FileNotFoundError:
            raise EditorUnavailable(f"editor {argv[0]!r} was not found") from None
        except OSError as exc:
            raise EditorUnavailable(f"cannot launch editor {argv[0]!r}: {exc}") from None


def _environment_command(env: Mapping[str, str] | None) -> str | None:
    values = os.environ if env is None else env
    return values.get("VISUAL") or values.get("EDITOR") or None


def _argv(command: str | None) -> list[str]:
    if not command:
        raise EditorUnavailable(
            "no editor configured; set [editor].command or export $VISUAL or $EDITOR"
        )
    try:
        argv = shlex.split(command)
    except ValueError as exc:
        raise EditorUnavailable(f"invalid editor command {command!r}: {exc}") from None
    if not argv:
        raise EditorUnavailable("editor command is empty")
    return argv

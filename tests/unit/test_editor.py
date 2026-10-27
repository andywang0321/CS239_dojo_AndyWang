"""Editor resolution and launching: configured command, $VISUAL, $EDITOR, absence."""

import shlex
import sys
from pathlib import Path

import pytest

from dojo.adapters.editor import EditorUnavailable, SystemEditor


def recording_editor(tmp_path: Path, name: str) -> tuple[str, Path]:
    log = tmp_path / f"{name}.log"
    script = tmp_path / f"{name}.py"
    script.write_text(
        "import pathlib, sys\n"
        f"pathlib.Path({str(log)!r}).write_text(sys.argv[1], encoding='utf-8')\n",
        encoding="utf-8",
    )
    command = f"{shlex.quote(sys.executable)} {shlex.quote(str(script))}"
    return command, log


def test_the_configured_command_wins_over_the_environment(tmp_path: Path) -> None:
    configured, configured_log = recording_editor(tmp_path, "configured")
    environment, environment_log = recording_editor(tmp_path, "environment")
    target = tmp_path / "settings.toml"
    editor = SystemEditor(command=configured, env={"VISUAL": environment, "EDITOR": environment})

    editor.open(target)

    assert configured_log.read_text(encoding="utf-8") == str(target)
    assert not environment_log.exists()


def test_visual_wins_over_editor(tmp_path: Path) -> None:
    visual, visual_log = recording_editor(tmp_path, "visual")
    editor, editor_log = recording_editor(tmp_path, "editor")
    target = tmp_path / "settings.toml"

    SystemEditor(env={"VISUAL": visual, "EDITOR": editor}).open(target)

    assert visual_log.read_text(encoding="utf-8") == str(target)
    assert not editor_log.exists()


def test_editor_is_the_fallback(tmp_path: Path) -> None:
    command, log = recording_editor(tmp_path, "fallback")
    target = tmp_path / "settings.toml"

    SystemEditor(env={"EDITOR": command}).open(target)

    assert log.read_text(encoding="utf-8") == str(target)


def test_no_configured_editor_is_a_typed_error() -> None:
    with pytest.raises(EditorUnavailable, match="VISUAL"):
        SystemEditor(env={}).open(Path("settings.toml"))


def test_a_missing_editor_binary_is_a_typed_error(tmp_path: Path) -> None:
    editor = SystemEditor(command="dojo-no-such-editor-anywhere", env={})

    with pytest.raises(EditorUnavailable, match="was not found"):
        editor.open(tmp_path / "settings.toml")


def test_an_unparseable_command_is_a_typed_error(tmp_path: Path) -> None:
    editor = SystemEditor(command='not-a-real "command', env={})

    with pytest.raises(EditorUnavailable, match="invalid editor command"):
        editor.open(tmp_path / "settings.toml")

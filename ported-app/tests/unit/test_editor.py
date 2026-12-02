"""Editor resolution and launching: DOJO_EDITOR, the settings default, quoting, absence."""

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


def test_dojo_editor_overrides_the_configured_command(tmp_path: Path) -> None:
    configured, configured_log = recording_editor(tmp_path, "configured")
    override, override_log = recording_editor(tmp_path, "override")
    target = tmp_path / "settings.toml"
    editor = SystemEditor(command=configured, env={"DOJO_EDITOR": override})

    editor.open(target)

    assert override_log.read_text(encoding="utf-8") == str(target)
    assert not configured_log.exists()


def test_the_configured_command_is_the_default(tmp_path: Path) -> None:
    configured, configured_log = recording_editor(tmp_path, "configured")
    other, other_log = recording_editor(tmp_path, "other")
    target = tmp_path / "settings.toml"
    editor = SystemEditor(command=configured, env={"EDITOR": other, "VISUAL": other})

    editor.open(target)

    assert configured_log.read_text(encoding="utf-8") == str(target)
    assert not other_log.exists()


def test_a_blank_dojo_editor_falls_back_to_the_configured_command(tmp_path: Path) -> None:
    configured, configured_log = recording_editor(tmp_path, "configured")
    target = tmp_path / "settings.toml"
    editor = SystemEditor(command=configured, env={"DOJO_EDITOR": "   "})

    editor.open(target)

    assert configured_log.read_text(encoding="utf-8") == str(target)


def test_dojo_editor_is_split_with_shell_quoting(tmp_path: Path) -> None:
    log = tmp_path / "quoted.log"
    directory = tmp_path / "editor dir"
    directory.mkdir()
    script = directory / "record.py"
    script.write_text(
        "import pathlib, sys\n"
        f"pathlib.Path({str(log)!r}).write_text(sys.argv[1], encoding='utf-8')\n",
        encoding="utf-8",
    )
    command = f'"{sys.executable}" "{script}"'
    target = tmp_path / "settings.toml"

    SystemEditor(env={"DOJO_EDITOR": command}).open(target)

    assert log.read_text(encoding="utf-8") == str(target)


def test_editor_and_visual_are_not_read(tmp_path: Path) -> None:
    editor, editor_log = recording_editor(tmp_path, "editor")
    visual, visual_log = recording_editor(tmp_path, "visual")

    with pytest.raises(EditorUnavailable, match="DOJO_EDITOR"):
        SystemEditor(env={"EDITOR": editor, "VISUAL": visual}).open(tmp_path / "settings.toml")

    assert not editor_log.exists()
    assert not visual_log.exists()


def test_no_configured_editor_is_a_typed_error() -> None:
    with pytest.raises(EditorUnavailable) as caught:
        SystemEditor(env={}).open(Path("settings.toml"))

    message = str(caught.value)
    assert "[editor].command" in message
    assert "DOJO_EDITOR" in message
    assert "$VISUAL" not in message
    assert "$EDITOR" not in message


def test_a_missing_editor_binary_is_a_typed_error(tmp_path: Path) -> None:
    editor = SystemEditor(env={"DOJO_EDITOR": "dojo-no-such-editor-anywhere"})

    with pytest.raises(EditorUnavailable, match="was not found"):
        editor.open(tmp_path / "settings.toml")


def test_an_unparseable_command_is_a_typed_error(tmp_path: Path) -> None:
    editor = SystemEditor(command='not-a-real "command', env={})

    with pytest.raises(EditorUnavailable, match="invalid editor command"):
        editor.open(tmp_path / "settings.toml")

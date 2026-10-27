"""End-to-end CLI tests against the example curriculum, offline and in tmp_path."""

import shutil
import subprocess
from collections.abc import Generator
from contextlib import contextmanager
from dataclasses import dataclass, field
from pathlib import Path

import pytest

from dojo.adapters.sqlite import SqliteRepo, connect
from dojo.adapters.toml_settings import TomlSettingsStore
from dojo.domain.settings import DEFAULT_SETTINGS
from dojo.runtime import cli
from dojo.runtime.cli import main
from dojo.runtime.compose import Context, build_context

REPO_ROOT = Path(__file__).resolve().parents[2]
EXAMPLE = REPO_ROOT / "curriculum-kit" / "example"


@pytest.fixture
def env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> dict[str, str]:
    values = {
        "DOJO_DATA_DIR": str(tmp_path / "data"),
        "DOJO_CONFIG_DIR": str(tmp_path / "config"),
        "DOJO_CURRICULA_DIR": str(tmp_path / "data" / "curricula"),
        "DOJO_DB_PATH": str(tmp_path / "data" / "dojo.db"),
        "HOME": str(tmp_path / "home"),
        "VISUAL": "",
        "EDITOR": "",
    }
    for key, value in values.items():
        monkeypatch.setenv(key, value)
    return values


def data_dir(env: dict[str, str]) -> Path:
    return Path(env["DOJO_DATA_DIR"])


def config_dir(env: dict[str, str]) -> Path:
    return Path(env["DOJO_CONFIG_DIR"])


def settings_file(env: dict[str, str]) -> Path:
    return config_dir(env) / "settings.toml"


@contextmanager
def open_repo(env: dict[str, str]) -> Generator[SqliteRepo]:
    connection = connect(Path(env["DOJO_DB_PATH"]))
    try:
        yield SqliteRepo(connection)
    finally:
        connection.close()


@dataclass
class RecordingEditor:
    opened: list[Path] = field(default_factory=list)

    def open(self, path: Path) -> None:
        self.opened.append(path)


def git(*args: str, cwd: Path) -> None:
    subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True, text=True)


def make_bare_repository(tmp_path: Path, source: Path) -> Path:
    work = tmp_path / "git-work"
    shutil.copytree(source, work)
    git("init", "-q", cwd=work)
    git("add", "-A", cwd=work)
    git(
        "-c",
        "user.name=Test",
        "-c",
        "user.email=test@example.invalid",
        "commit",
        "-q",
        "-m",
        "initial",
        cwd=work,
    )
    bare = tmp_path / "origin.git"
    git("clone", "-q", "--bare", str(work), str(bare), cwd=tmp_path)
    return bare


def test_help_lists_the_six_subcommands_and_the_daily_entrypoint(capsys) -> None:
    with pytest.raises(SystemExit) as exit_info:
        main(["--help"])

    assert exit_info.value.code == 0
    output = capsys.readouterr().out
    for command in ("progress", "history", "curricula", "enroll", "unenroll", "settings"):
        assert command in output
    assert "daily entrypoint" in output


def test_version_is_printed(capsys) -> None:
    with pytest.raises(SystemExit) as exit_info:
        main(["--version"])

    assert exit_info.value.code == 0
    assert "dojo 0.1.0" in capsys.readouterr().out


def test_nothing_enrolled_points_at_dojo_enroll(env: dict[str, str], capsys) -> None:
    assert main([]) == 0
    assert "dojo enroll" in capsys.readouterr().out

    assert main(["progress"]) == 0
    assert "dojo enroll" in capsys.readouterr().out

    assert main(["curricula"]) == 0
    assert "No curricula enrolled" in capsys.readouterr().out

    assert main(["history"]) == 0
    assert "No sessions yet." in capsys.readouterr().out

    assert main(["history", "--limit", "5"]) == 0
    assert "No sessions yet." in capsys.readouterr().out

    assert main(["progress", "unknown"]) == 1
    assert "Unknown curriculum" in capsys.readouterr().out


def test_enroll_then_the_read_commands_then_unenroll(env: dict[str, str], capsys) -> None:
    assert main(["enroll", str(EXAMPLE)]) == 0
    output = capsys.readouterr().out
    assert "dojo example" in output
    assert "example" in output
    assert "items: 3" in output
    assert str(EXAMPLE.resolve()) in output

    link = data_dir(env) / "curricula" / "example"
    assert link.is_symlink()
    assert link.resolve() == EXAMPLE.resolve()
    assert TomlSettingsStore(settings_file(env)).load().active_curriculum == "example"

    assert main(["curricula"]) == 0
    output = capsys.readouterr().out
    assert "*" in output
    assert "example" in output
    assert "dojo example" in output
    assert "3" in output

    assert main(["progress"]) == 0
    output = capsys.readouterr().out
    assert "Basics" in output
    assert "Collections" in output
    assert "Shout" in output
    assert "next" in output
    assert "locked" in output
    assert "0/3" in output

    assert main(["progress", "example"]) == 0
    assert "Dedupe" in capsys.readouterr().out

    assert main([]) == 0
    output = capsys.readouterr().out
    assert "dojo example" in output
    assert "Due: 0" in output
    assert "Shout" in output
    assert "Done: 0/3" in output

    assert main(["history"]) == 0
    assert "No sessions yet." in capsys.readouterr().out

    assert main(["unenroll", "example"]) == 0
    assert "Unenrolled example" in capsys.readouterr().out
    assert TomlSettingsStore(settings_file(env)).load().active_curriculum is None

    with open_repo(env) as repo:
        records = repo.curricula()
        assert repo.history(20) == []
        assert [(record.id, record.enrolled, record.item_count) for record in records] == [
            ("example", False, 3)
        ]
        assert repo.curriculum("example") is not None

    assert link.exists()
    assert main(["curricula"]) == 0
    assert "No curricula enrolled" in capsys.readouterr().out
    assert main([]) == 0
    assert "dojo enroll" in capsys.readouterr().out


def test_unknown_or_already_unenrolled_curriculum_returns_one(env: dict[str, str], capsys) -> None:
    assert main(["unenroll", "nope"]) == 1
    assert "unknown curriculum" in capsys.readouterr().out

    assert main(["enroll", str(EXAMPLE)]) == 0
    capsys.readouterr()
    assert main(["unenroll", "example"]) == 0
    assert main(["unenroll", "example"]) == 1
    assert "not enrolled" in capsys.readouterr().out


def test_an_invalid_manifest_returns_one_and_leaves_no_install(
    env: dict[str, str], capsys, tmp_path: Path
) -> None:
    source = tmp_path / "broken"
    source.mkdir()
    (source / "curriculum.toml").write_text("[dojo]\nformat = 1\n", encoding="utf-8")

    assert main(["enroll", str(source)]) == 1

    output = capsys.readouterr().out
    assert "error:" in output
    assert "missing required key" in output
    assert list((data_dir(env) / "curricula").iterdir()) == []
    assert (source / "curriculum.toml").is_file()
    with open_repo(env) as repo:
        assert repo.curricula() == []


def test_an_invalid_git_manifest_discards_the_clone(
    env: dict[str, str], capsys, tmp_path: Path
) -> None:
    source = tmp_path / "broken"
    source.mkdir()
    (source / "curriculum.toml").write_text("[dojo]\nformat = 1\n", encoding="utf-8")
    bare = make_bare_repository(tmp_path, source)

    assert main(["enroll", bare.as_uri()]) == 1

    assert "error:" in capsys.readouterr().out
    assert list((data_dir(env) / "curricula").iterdir()) == []
    assert bare.is_dir()


def test_a_git_enrollment_stores_paths_in_the_installed_root(
    env: dict[str, str], capsys, tmp_path: Path
) -> None:
    bare = make_bare_repository(tmp_path, EXAMPLE)

    assert main(["enroll", bare.as_uri()]) == 0

    installed = data_dir(env) / "curricula" / "example"
    assert installed.is_dir()
    assert not installed.is_symlink()
    assert (installed / "curriculum.toml").is_file()
    assert str(installed.resolve()) in capsys.readouterr().out
    assert not [path for path in (data_dir(env) / "curricula").iterdir() if ".tmp-" in path.name]

    with open_repo(env) as repo:
        curriculum = repo.curriculum("example")
        assert curriculum is not None
        assert curriculum.root == installed.resolve()
        assert len(curriculum.items) == 3
        for item in curriculum.items:
            assert item.statement.is_relative_to(installed)
            assert item.statement.is_file()
            assert item.workspace.is_relative_to(installed)
            assert item.workspace.is_dir()


def test_settings_creates_the_file_and_opens_the_editor(env: dict[str, str], capsys) -> None:
    context: Context = build_context()
    editor = RecordingEditor()
    context.editor = editor
    try:
        assert main(["settings"], context=context) == 0
    finally:
        context.close()

    assert editor.opened == [settings_file(env)]
    assert settings_file(env).is_file()
    assert TomlSettingsStore(settings_file(env)).load() == DEFAULT_SETTINGS
    assert str(settings_file(env)) in capsys.readouterr().out


def test_settings_without_an_editor_prints_the_path_and_hint(env: dict[str, str], capsys) -> None:
    assert main(["settings"]) == 0

    output = capsys.readouterr().out
    assert str(settings_file(env)) in output
    assert "[editor].command" in output
    assert "$VISUAL" in output
    assert settings_file(env).is_file()


def test_settings_opens_a_malformed_file_with_the_environment_editor(
    env: dict[str, str], monkeypatch: pytest.MonkeyPatch, capsys
) -> None:
    path = settings_file(env)
    path.parent.mkdir(parents=True)
    original = b"not toml [[["
    path.write_bytes(original)
    monkeypatch.setenv("EDITOR", "true")

    assert main(["settings"]) == 0

    assert str(path) in capsys.readouterr().out
    assert path.read_bytes() == original


def test_settings_reports_a_malformed_file_without_an_editor(env: dict[str, str], capsys) -> None:
    path = settings_file(env)
    path.parent.mkdir(parents=True)
    original = b"not toml [[["
    path.write_bytes(original)

    assert main(["settings"]) == 0

    output = capsys.readouterr().out
    assert str(path) in output
    assert "[editor].command" in output
    assert "$VISUAL" in output
    assert path.read_bytes() == original


def test_a_malformed_settings_file_is_reported(env: dict[str, str], capsys) -> None:
    path = settings_file(env)
    path.parent.mkdir(parents=True)
    path.write_text("not toml [[[", encoding="utf-8")

    assert main(["curricula"]) == 1

    output = capsys.readouterr().out
    assert "error:" in output
    assert "invalid TOML" in output


def test_keyboard_interrupt_returns_130(monkeypatch: pytest.MonkeyPatch) -> None:
    def interrupt(*, tolerate_settings_error: bool = False) -> Context:
        raise KeyboardInterrupt

    monkeypatch.setattr(cli, "build_context", interrupt)

    assert main([]) == 130


def test_eof_returns_one(monkeypatch: pytest.MonkeyPatch, capsys) -> None:
    def eof(*, tolerate_settings_error: bool = False) -> Context:
        raise EOFError

    monkeypatch.setattr(cli, "build_context", eof)

    assert main([]) == 1
    assert "Input closed." in capsys.readouterr().out

"""Path resolution from the environment: DOJO_* overrides, then XDG, then home."""

from pathlib import Path

from dojo.runtime.config import Paths, paths_from_env


def test_defaults_use_xdg_fallbacks_under_home(tmp_path: Path) -> None:
    home = tmp_path / "home"

    paths = paths_from_env(env={}, home=home)

    assert paths == Paths(
        data_dir=home / ".local" / "share" / "dojo",
        config_dir=home / ".config" / "dojo",
        curricula_dir=home / ".local" / "share" / "dojo" / "curricula",
        db_path=home / ".local" / "share" / "dojo" / "dojo.db",
        workbench_dir=home / ".local" / "share" / "dojo" / "workbench",
    )


def test_xdg_homes_are_honoured(tmp_path: Path) -> None:
    env = {
        "XDG_DATA_HOME": str(tmp_path / "xdg-data"),
        "XDG_CONFIG_HOME": str(tmp_path / "xdg-config"),
    }

    paths = paths_from_env(env=env, home=tmp_path / "home")

    assert paths.data_dir == tmp_path / "xdg-data" / "dojo"
    assert paths.config_dir == tmp_path / "xdg-config" / "dojo"
    assert paths.curricula_dir == tmp_path / "xdg-data" / "dojo" / "curricula"
    assert paths.db_path == tmp_path / "xdg-data" / "dojo" / "dojo.db"
    assert paths.workbench_dir == tmp_path / "xdg-data" / "dojo" / "workbench"


def test_dojo_overrides_win_and_drive_the_nested_defaults(tmp_path: Path) -> None:
    env = {
        "DOJO_DATA_DIR": str(tmp_path / "data"),
        "DOJO_CONFIG_DIR": str(tmp_path / "config"),
        "XDG_DATA_HOME": str(tmp_path / "ignored-data"),
        "XDG_CONFIG_HOME": str(tmp_path / "ignored-config"),
    }

    paths = paths_from_env(env=env, home=tmp_path / "home")

    assert paths.data_dir == tmp_path / "data"
    assert paths.config_dir == tmp_path / "config"
    assert paths.curricula_dir == tmp_path / "data" / "curricula"
    assert paths.db_path == tmp_path / "data" / "dojo.db"
    assert paths.workbench_dir == tmp_path / "data" / "workbench"


def test_each_path_can_be_overridden_independently(tmp_path: Path) -> None:
    env = {
        "DOJO_DATA_DIR": str(tmp_path / "data"),
        "DOJO_CURRICULA_DIR": str(tmp_path / "elsewhere" / "curricula"),
        "DOJO_DB_PATH": str(tmp_path / "db" / "custom.db"),
        "DOJO_WORKBENCH_DIR": str(tmp_path / "elsewhere" / "workbench"),
    }

    paths = paths_from_env(env=env, home=tmp_path / "home")

    assert paths.curricula_dir == tmp_path / "elsewhere" / "curricula"
    assert paths.db_path == tmp_path / "db" / "custom.db"
    assert paths.workbench_dir == tmp_path / "elsewhere" / "workbench"


def test_empty_values_fall_back_to_defaults(tmp_path: Path) -> None:
    env = {"DOJO_DATA_DIR": "", "XDG_DATA_HOME": "", "DOJO_WORKBENCH_DIR": ""}

    paths = paths_from_env(env=env, home=tmp_path / "home")

    assert paths.data_dir == tmp_path / "home" / ".local" / "share" / "dojo"
    assert paths.workbench_dir == paths.data_dir / "workbench"

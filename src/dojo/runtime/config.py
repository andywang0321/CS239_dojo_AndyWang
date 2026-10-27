"""Resolve the directories and files dojo uses.

Nothing is read from the environment at import time: `paths_from_env` is called by the
composition root, so tests and alternate profiles can redirect every path.
"""

import os
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True, slots=True)
class Paths:
    data_dir: Path
    config_dir: Path
    curricula_dir: Path
    db_path: Path
    workbench_dir: Path


def paths_from_env(env: Mapping[str, str] | None = None, home: Path | None = None) -> Paths:
    """Build the path set from ``DOJO_*``, falling back to XDG and home defaults."""
    values = os.environ if env is None else env
    home_dir = Path.home() if home is None else home
    data_dir = _path(
        values,
        "DOJO_DATA_DIR",
        _path(values, "XDG_DATA_HOME", home_dir / ".local" / "share") / "dojo",
    )
    config_dir = _path(
        values,
        "DOJO_CONFIG_DIR",
        _path(values, "XDG_CONFIG_HOME", home_dir / ".config") / "dojo",
    )
    return Paths(
        data_dir=data_dir,
        config_dir=config_dir,
        curricula_dir=_path(values, "DOJO_CURRICULA_DIR", data_dir / "curricula"),
        db_path=_path(values, "DOJO_DB_PATH", data_dir / "dojo.db"),
        workbench_dir=_path(values, "DOJO_WORKBENCH_DIR", data_dir / "workbench"),
    )


def _path(values: Mapping[str, str], key: str, fallback: Path) -> Path:
    value = values.get(key)
    return Path(value) if value else fallback

"""Materialise a curriculum item's workspace and read it back.

The adapter owns the filesystem: `create` copies the item's template into the session's
directory, `snapshot` reads the UTF-8 files for assessment, and `run` executes the
visible check. A timeout or a missing binary is a value, never an exception; callers
render it and carry on.
"""

import os
import shutil
import subprocess
from collections.abc import Iterator, Sequence
from pathlib import Path

from dojo.app.ports import CommandResult, Snapshot
from dojo.domain.catalog import Curriculum, Item
from dojo.domain.ids import SessionId
from dojo.domain.learning import SubmissionFile

#: Build, harness and VCS artefacts that never belong in a student's workspace.
EXCLUDED_NAMES = frozenset(
    {
        "__pycache__",
        ".venv",
        ".git",
        "node_modules",
        ".pytest_cache",
        ".ruff_cache",
        ".mypy_cache",
    }
)


class WorkbenchWorkspace:
    def __init__(self, workbench_dir: Path) -> None:
        self._workbench_dir = workbench_dir

    def create(self, curriculum: Curriculum, item: Item, session_id: SessionId) -> Path:
        destination = self._workbench_dir / curriculum.id / item.id / session_id
        template = item.workspace
        if not template.exists():
            raise FileNotFoundError(f"workspace template does not exist: {template}")
        if destination.exists():
            raise FileExistsError(f"session workspace already exists: {destination}")
        if template.is_dir():
            shutil.copytree(template, destination, ignore=_ignore)
        else:
            destination.mkdir(parents=True)
            shutil.copyfile(template, destination / template.name)
        return destination

    def exists(self, path: Path) -> bool:
        return path.exists()

    def snapshot(self, root: Path) -> Snapshot:
        files: list[SubmissionFile] = []
        skipped: list[str] = []
        paths = sorted(_workspace_files(root), key=lambda path: path.relative_to(root).as_posix())
        for path in paths:
            relative = path.relative_to(root).as_posix()
            try:
                content = path.read_text(encoding="utf-8")
            except UnicodeDecodeError:
                skipped.append(relative)
            else:
                files.append(SubmissionFile(path=relative, content=content))
        return Snapshot(files=tuple(files), skipped=tuple(skipped))

    def run(self, root: Path, argv: Sequence[str], timeout: float) -> CommandResult:
        try:
            completed = subprocess.run(
                list(argv),
                cwd=root,
                capture_output=True,
                text=True,
                timeout=timeout,
                check=False,
            )
        except subprocess.TimeoutExpired as exc:
            return CommandResult(
                exit_code=-1,
                stdout=_text(exc.stdout),
                stderr=_text(exc.stderr),
                timed_out=True,
            )
        except OSError as exc:
            return CommandResult(exit_code=-1, stdout="", stderr=str(exc), timed_out=False)
        return CommandResult(
            exit_code=completed.returncode,
            stdout=completed.stdout,
            stderr=completed.stderr,
            timed_out=False,
        )


def _ignore(_directory: str, names: list[str]) -> set[str]:
    return {name for name in names if name in EXCLUDED_NAMES}


def _workspace_files(root: Path) -> Iterator[Path]:
    for directory, dirnames, filenames in os.walk(root):
        dirnames[:] = sorted(name for name in dirnames if name not in EXCLUDED_NAMES)
        for name in sorted(filenames):
            if name not in EXCLUDED_NAMES:
                yield Path(directory) / name


def _text(output: str | bytes | None) -> str:
    if isinstance(output, bytes):
        return output.decode("utf-8", "replace")
    return output or ""

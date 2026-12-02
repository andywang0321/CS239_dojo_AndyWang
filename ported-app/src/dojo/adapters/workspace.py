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
from typing import Final

from policy_port.adapter import observed, check_subprocess as subprocess

from dojo.app.ports import CommandResult, Snapshot
from dojo.domain.catalog import Curriculum, Item
from dojo.domain.ids import SessionId
from dojo.domain.learning import SubmissionFile

#: The harness directory: the visible check lives here, not in the student's view.
HIDDEN_DIR: Final = ".dojo"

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
        HIDDEN_DIR,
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
        _hide_check(destination, item.check)
        _prepend_statement(destination, item.statement)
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

    @observed
    def run(self, root: Path, argv: Sequence[str], timeout: float) -> CommandResult:
        try:
            completed = subprocess.run(
                list(_visible_argv(root, argv)),
                cwd=root,
                env=_env(root),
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


def _hide_check(root: Path, argv: Sequence[str] | None) -> None:
    """Move the files the check command runs out of the student's view.

    A curriculum's visible check is shipped in the workspace template so the manifest can
    name it. The student should see the exercise, not the harness, so each existing file
    argument moves to ``.dojo/``; the execution path is rewritten at run time.
    """
    if argv is None:
        return
    hidden = root / HIDDEN_DIR
    for token in argv:
        candidate = root / token
        if token == "solution.py" or Path(token).is_absolute() or not candidate.is_file():
            continue
        if candidate.is_relative_to(hidden):
            continue
        target = hidden / token
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.move(str(candidate), str(target))
        _link_solution(root, hidden)


def _link_solution(root: Path, hidden: Path) -> None:
    """A check that loads its sibling solution.py by path still finds the student's file."""
    solution = root / "solution.py"
    link = hidden / "solution.py"
    if solution.is_file() and not link.exists():
        link.symlink_to(Path("..") / "solution.py")


def _prepend_statement(root: Path, statement: Path) -> None:
    """Put the statement at the top of ``solution.py`` as a docstring, once per session."""
    solution = root / "solution.py"
    if not solution.is_file() or not statement.is_file():
        return
    text = statement.read_text(encoding="utf-8").rstrip("\n")
    escaped = text.replace("\\", "\\\\").replace('"""', '\\"\\"\\"')
    prefix = f'"""{escaped}"""\n\n'
    solution.write_text(prefix + solution.read_text(encoding="utf-8"), encoding="utf-8")


def _visible_argv(root: Path, argv: Sequence[str]) -> Iterator[str]:
    hidden = root / HIDDEN_DIR
    for token in argv:
        candidate = hidden / token
        visible = root / token
        if not visible.exists() and candidate.exists():
            yield candidate.relative_to(root).as_posix()
        else:
            yield token


def _env(root: Path) -> dict[str, str]:
    env = dict(os.environ)
    existing = env.get("PYTHONPATH")
    env["PYTHONPATH"] = str(root) if not existing else f"{root}{os.pathsep}{existing}"
    return env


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

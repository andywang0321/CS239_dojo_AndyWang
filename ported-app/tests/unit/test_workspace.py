"""The workbench adapter: template copy, snapshot and check execution."""

import sys
from pathlib import Path

import pytest

from dojo.adapters.workspace import EXCLUDED_NAMES, WorkbenchWorkspace
from dojo.app.ports import CommandResult
from dojo.domain.catalog import Curriculum, Display, Item, Topic
from dojo.domain.learning import SubmissionFile

CURRICULUM = "example"
SESSION = "session-1"


def _curriculum(root: Path) -> Curriculum:
    return Curriculum(
        id=CURRICULUM,
        title="Example",
        version="0.1.0",
        source="local",
        license="CC0-1.0",
        root=root,
        manifest_hash="0" * 64,
        topics=(Topic(id="basics", title="Basics", summary="", prereqs=(), position=0),),
        items=(),
        evaluators=(),
        display=Display(topic="Module", item="Exercise", outline="Path"),
        server=None,
        capabilities={},
        contracts=(),
    )


def _item(workspace: Path, *, check: tuple[str, ...] | None = None) -> Item:
    return Item(
        id="shout",
        topic="basics",
        title="Shout",
        difficulty=None,
        position=0,
        external_id=None,
        retired=False,
        statement=workspace.parent / "statement.md",
        workspace=workspace,
        check=check,
        evaluators=(),
        claims=(),
    )


def _workspace(tmp_path: Path) -> WorkbenchWorkspace:
    return WorkbenchWorkspace(tmp_path / "workbench")


def test_create_copies_a_directory_template(tmp_path: Path) -> None:
    template = tmp_path / "template"
    (template / "nested").mkdir(parents=True)
    (template / "solution.py").write_text("print('hi')\n", encoding="utf-8")
    (template / "nested" / "data.txt").write_text("data\n", encoding="utf-8")

    root = _workspace(tmp_path).create(_curriculum(tmp_path), _item(template), SESSION)

    assert root == tmp_path / "workbench" / CURRICULUM / "shout" / SESSION
    assert (root / "solution.py").read_text(encoding="utf-8") == "print('hi')\n"
    assert (root / "nested" / "data.txt").read_text(encoding="utf-8") == "data\n"


def test_create_skips_build_and_environment_directories(tmp_path: Path) -> None:
    template = tmp_path / "template"
    template.mkdir()
    (template / "solution.py").write_text("print('hi')\n", encoding="utf-8")
    for name in EXCLUDED_NAMES:
        (template / name).mkdir()
        (template / name / "stale.txt").write_text("stale\n", encoding="utf-8")

    root = _workspace(tmp_path).create(_curriculum(tmp_path), _item(template), SESSION)

    assert (root / "solution.py").read_text(encoding="utf-8") == "print('hi')\n"
    assert not [path for path in root.iterdir() if path.name in EXCLUDED_NAMES]


def test_create_copies_a_file_template_into_the_session_directory(tmp_path: Path) -> None:
    template = tmp_path / "template.py"
    template.write_text("print('single')\n", encoding="utf-8")

    root = _workspace(tmp_path).create(_curriculum(tmp_path), _item(template), SESSION)

    assert root.is_dir()
    assert (root / "template.py").read_text(encoding="utf-8") == "print('single')\n"


def test_create_never_overwrites_a_session_directory(tmp_path: Path) -> None:
    template = tmp_path / "template"
    template.mkdir()
    (template / "solution.py").write_text("original\n", encoding="utf-8")
    workspace = _workspace(tmp_path)
    root = workspace.create(_curriculum(tmp_path), _item(template), SESSION)
    (root / "solution.py").write_text("edited\n", encoding="utf-8")

    with pytest.raises(FileExistsError, match="already exists"):
        workspace.create(_curriculum(tmp_path), _item(template), SESSION)

    assert (root / "solution.py").read_text(encoding="utf-8") == "edited\n"


def test_exists_reports_the_final_session_directory(tmp_path: Path) -> None:
    template = tmp_path / "template"
    template.mkdir()
    workspace = _workspace(tmp_path)
    root = workspace.create(_curriculum(tmp_path), _item(template), SESSION)

    assert workspace.exists(root)
    assert not workspace.exists(tmp_path / "workbench" / CURRICULUM / "ghost")


def test_snapshot_reads_utf8_files_relative_and_skips_binary(tmp_path: Path) -> None:
    root = tmp_path / "session"
    (root / "nested").mkdir(parents=True)
    (root / "solution.py").write_text("print('hi')\n", encoding="utf-8")
    (root / "nested" / "notes.md").write_text("héllo\n", encoding="utf-8")
    (root / "data.bin").write_bytes(b"\xff\xfe\x00")
    (root / "__pycache__").mkdir()
    (root / "__pycache__" / "solution.pyc").write_bytes(b"\xff")

    snapshot = _workspace(tmp_path).snapshot(root)

    assert snapshot.files == (
        SubmissionFile(path="nested/notes.md", content="héllo\n"),
        SubmissionFile(path="solution.py", content="print('hi')\n"),
    )
    assert snapshot.skipped == ("data.bin",)


def test_run_captures_a_successful_command(tmp_path: Path) -> None:
    (tmp_path / "data.txt").write_text("hi\n", encoding="utf-8")

    result = _workspace(tmp_path).run(
        tmp_path, [sys.executable, "-c", "print(open('data.txt').read().strip())"], 10.0
    )

    assert result == CommandResult(exit_code=0, stdout="hi\n", stderr="", timed_out=False)


def test_run_captures_a_failing_command(tmp_path: Path) -> None:
    result = _workspace(tmp_path).run(
        tmp_path,
        [sys.executable, "-c", "print('out'); import sys; sys.stderr.write('bad'); sys.exit(3)"],
        10.0,
    )

    assert result.exit_code == 3
    assert result.stdout == "out\n"
    assert result.stderr == "bad"
    assert not result.timed_out


def test_run_times_out_as_a_value(tmp_path: Path) -> None:
    result = _workspace(tmp_path).run(
        tmp_path, [sys.executable, "-c", "import time; time.sleep(5)"], 0.25
    )

    assert result.exit_code == -1
    assert result.timed_out


def test_a_missing_command_is_a_value(tmp_path: Path) -> None:
    result = _workspace(tmp_path).run(tmp_path, ["dojo-no-such-binary"], 10.0)

    assert result.exit_code == -1
    assert not result.timed_out
    assert "dojo-no-such-binary" in result.stderr


def test_create_hides_the_check_and_prepends_the_statement(tmp_path: Path) -> None:
    statement = tmp_path / "statement.md"
    statement.write_text("Shout the text.\n", encoding="utf-8")
    template = tmp_path / "template"
    template.mkdir()
    (template / "solution.py").write_text("def shout(text):\n    return text.upper()\n")
    (template / "check.py").write_text(
        "from solution import shout\nassert shout('dojo') == 'DOJO'\nprint('checked')\n"
    )
    item = _item(template, check=("python", "check.py"))

    root = _workspace(tmp_path).create(_curriculum(tmp_path), item, SESSION)

    assert not (root / "check.py").exists()
    assert (root / ".dojo" / "check.py").is_file()
    solution = (root / "solution.py").read_text()
    assert solution.startswith('"""Shout the text.')
    snapshot = _workspace(tmp_path).snapshot(root)
    assert [file.path for file in snapshot.files] == ["solution.py"]

    result = _workspace(tmp_path).run(root, ("python", "check.py"), 10.0)
    assert result.exit_code == 0, result.stderr
    assert result.stdout.strip() == "checked"


def test_a_statement_docstring_escapes_triple_quotes(tmp_path: Path) -> None:
    statement = tmp_path / "statement.md"
    statement.write_text('A """quoted""" statement.\n', encoding="utf-8")
    template = tmp_path / "template"
    template.mkdir()
    (template / "solution.py").write_text("x = 1\n")

    root = _workspace(tmp_path).create(_curriculum(tmp_path), _item(template), SESSION)

    solution = (root / "solution.py").read_text()
    assert solution.startswith(r'"""A \"\"\"quoted\"\"\" statement.')
    compile(solution, str(root / "solution.py"), "exec")


def test_a_check_that_loads_solution_by_path_follows_the_link(tmp_path: Path) -> None:
    template = tmp_path / "template"
    template.mkdir()
    (template / "solution.py").write_text("def shout(text):\n    return text.upper()\n")
    (template / "check.py").write_text(
        "import importlib.util\n"
        "from pathlib import Path\n"
        "path = Path(__file__).with_name('solution.py')\n"
        "spec = importlib.util.spec_from_file_location('artifact', path)\n"
        "artifact = importlib.util.module_from_spec(spec)\n"
        "spec.loader.exec_module(artifact)\n"
        "assert artifact.shout('dojo') == 'DOJO'\n"
        "print('path check ok')\n"
    )
    item = _item(template, check=("python", "check.py"))

    root = _workspace(tmp_path).create(_curriculum(tmp_path), item, SESSION)
    assert (root / ".dojo" / "solution.py").is_symlink()

    result = _workspace(tmp_path).run(root, ("python", "check.py"), 10.0)
    assert result.exit_code == 0, result.stderr
    assert result.stdout.strip() == "path check ok"

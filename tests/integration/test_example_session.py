"""The real example demo: enroll against the actual `uv run` server, then submit a pass.

This is the only test that starts a curriculum's real MCP server. The example is copied to
`tmp_path` first, so its `.venv` and caches never touch the repository. The server inherits
`UV_CACHE_DIR` from the environment (the MCP adapter forwards it), so a warm cache keeps
the run offline; the first run on a cold cache needs the project's package index.
"""

import importlib
import shutil
import sys
from dataclasses import dataclass, field
from pathlib import Path

import pytest

from dojo.adapters.sqlite import connect
from dojo.runtime.cli import main
from dojo.runtime.compose import build_context

# `mcp.client.stdio` binds `sys.stderr` as a default argument when it is imported. Bind it
# here, with the interpreter's real stderr installed, so a pytest capture fixture cannot
# replace it and close the stream that a later server start hands to a subprocess.
_SAVED_STDERR = sys.stderr
sys.stderr = sys.__stderr__ or sys.stderr
try:
    importlib.import_module("mcp.client.stdio")
finally:
    sys.stderr = _SAVED_STDERR

REPO_ROOT = Path(__file__).resolve().parents[2]
EXAMPLE = REPO_ROOT / "curriculum-kit" / "example"
CORRECT_SHOUT = "def shout(text: str) -> str:\n    return text.upper()\n"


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
    for key in ("DEEPSEEK_API_KEY", "OPENAI_API_KEY", "ANTHROPIC_API_KEY"):
        monkeypatch.delenv(key, raising=False)
    return values


@dataclass
class DemoEditor:
    solution: str
    opened: list[Path] = field(default_factory=list)

    def open(self, path: Path) -> None:
        self.opened.append(path)
        (path / "solution.py").write_text(self.solution, encoding="utf-8")


def feed(monkeypatch: pytest.MonkeyPatch, *commands: str) -> None:
    values = iter(commands)

    def fake_input(prompt: str = "") -> str:
        return next(values)

    monkeypatch.setattr("builtins.input", fake_input)


def evidence_rows(path: Path) -> list[tuple[str, str, str, str]]:
    connection = connect(path)
    try:
        return [
            (row["evaluator_id"], row["assurance"], row["outcome"], row["summary"])
            for row in connection.execute("SELECT * FROM evidence")
        ]
    finally:
        connection.close()


def test_the_example_demo_enrolls_and_a_session_passes(
    env: dict[str, str], tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys
) -> None:
    source = tmp_path / "example"
    shutil.copytree(EXAMPLE, source, ignore=shutil.ignore_patterns(".venv", "__pycache__"))
    editor = DemoEditor(CORRECT_SHOUT)
    context = build_context()
    context.editor = editor
    try:
        assert main(["enroll", str(source)], context=context) == 0
        context.settings = context.settings_store.load()
        assert "Enrolled dojo example" in capsys.readouterr().out
        assert (source / ".venv").is_dir()

        feed(monkeypatch, "check", "submit")
        assert main([], context=context) == 0

        output = capsys.readouterr().out
        [workspace] = editor.opened
        assert workspace.is_dir()
        assert "check exited 0" in output
        assert "ok   shout('dojo')" in output
        assert "tests" in output
        assert "machine" in output
        assert "pass" in output
        assert "5/5 private cases passed" in output
        assert "Grade: 3 (pass)" in output
        assert "Next review:" in output
        assert "review unavailable" in output

        [card] = context.repo.cards("example")
        assert card.item == "shout"
        [record] = context.repo.history(20)
        assert record.item_title == "Shout"
        assert record.grade == 3
        assert record.outcome is not None and record.outcome.value == "pass"
        assert evidence_rows(Path(env["DOJO_DB_PATH"])) == [
            ("tests", "machine", "pass", "5/5 private cases passed")
        ]

        assert main(["history"], context=context) == 0
        history = capsys.readouterr().out
        assert "Shout" in history
        assert "pass" in history
        assert main(["progress"], context=context) == 0
        assert "1/3 done" in capsys.readouterr().out

        feed(monkeypatch, "quit")
        assert main([], context=context) == 0
        assert "Sum the evens" in capsys.readouterr().out
    finally:
        context.close()

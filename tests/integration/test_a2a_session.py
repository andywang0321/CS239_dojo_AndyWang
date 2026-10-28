"""The real A2A demo: enroll, submit and review against the reference agent.

This is the only module that starts the reference reviewer. Everything else in the suite
is offline; here the engine talks to a real HTTP(S) card and JSON-RPC endpoint on
loopback, and to the example's real MCP server in a temporary copy (so its `.venv` never
touches the repository). `UV_CACHE_DIR` and the rest of the suite environment are passed
to the `uv run` child, so a warm cache keeps the run offline.
"""

import importlib
import os
import signal
import socket
import subprocess
import sys
import time
import urllib.request
from collections.abc import Iterator
from dataclasses import dataclass, field
from pathlib import Path

import pytest

from dojo.adapters.sqlite import connect
from dojo.app.a2a import AgentProbe
from dojo.domain.catalog import Agent
from dojo.protocol.contracts import ReviewResult
from dojo.runtime.cli import main
from dojo.runtime.compose import build_context
from integration.support import REPO_ROOT, DemoEditor, copy_example, plain

# `mcp.client.stdio` binds `sys.stderr` as a default argument when it is imported. Bind it
# here, with the interpreter's real stderr installed, so a pytest capture fixture cannot
# replace it and close the stream that a later server start hands to a subprocess.
_SAVED_STDERR = sys.stderr
sys.stderr = sys.__stderr__ or sys.stderr
try:
    importlib.import_module("mcp.client.stdio")
finally:
    sys.stderr = _SAVED_STDERR

CARD_URL = "http://127.0.0.1:8765/.well-known/agent-card.json"
PORT = 8765
START_TIMEOUT_SECONDS = 90.0
CORRECT_SHOUT = "def shout(text: str) -> str:\n    return text.upper()\n"
SUMMARY = "Review of shout in example: grade 3 (pass); 1 of 1 evaluator reports passed."
STRENGTH = "tests passed with machine assurance: 5/5 private cases passed"


@pytest.fixture
def env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> dict[str, str]:
    values = {
        "DOJO_DATA_DIR": str(tmp_path / "data"),
        "DOJO_CONFIG_DIR": str(tmp_path / "config"),
        "DOJO_CURRICULA_DIR": str(tmp_path / "data" / "curricula"),
        "DOJO_DB_PATH": str(tmp_path / "data" / "dojo.db"),
        "HOME": str(tmp_path / "home"),
        "DOJO_EDITOR": "",
    }
    for key, value in values.items():
        monkeypatch.setenv(key, value)
    monkeypatch.delenv("DOJO_API_KEY", raising=False)
    return values


@dataclass
class ReferenceAgent:
    """The `uv run` child process serving the reference reviewer on port 8765."""

    process: subprocess.Popen[bytes]
    log: Path

    def wait_until_ready(self) -> None:
        deadline = time.monotonic() + START_TIMEOUT_SECONDS
        while time.monotonic() < deadline:
            code = self.process.poll()
            if code is not None:
                pytest.fail(
                    f"the reference agent exited with {code} before serving its card:\n"
                    f"{self._output()}"
                )
            if _card_ready():
                return
            time.sleep(0.1)
        pytest.fail(
            f"the reference agent did not serve {CARD_URL} within "
            f"{START_TIMEOUT_SECONDS:.0f}s:\n{self._output()}"
        )

    def stop(self) -> None:
        """Stop the server (idempotently) and wait until the port is released."""
        if self.process.poll() is None:
            self._signal(signal.SIGTERM)
            try:
                self.process.wait(timeout=10)
            except subprocess.TimeoutExpired:
                self._signal(signal.SIGKILL)
                self.process.wait(timeout=10)
        deadline = time.monotonic() + 10
        while _port_open() and time.monotonic() < deadline:
            time.sleep(0.05)
        if _port_open():
            pytest.fail("the reference agent did not release port 8765")

    def _signal(self, number: int) -> None:
        if hasattr(os, "killpg"):
            try:
                os.killpg(os.getpgid(self.process.pid), number)
                return
            except ProcessLookupError:
                return
        self.process.send_signal(number)

    def _output(self) -> str:
        return self.log.read_text(encoding="utf-8", errors="replace")


@pytest.fixture
def reference_agent(tmp_path: Path, env: dict[str, str]) -> Iterator[ReferenceAgent]:
    _require_port_free()
    log = tmp_path / "reference-agent.log"
    command = [
        "uv",
        "run",
        "--project",
        "curriculum-kit/a2a-reviewer",
        "python",
        "curriculum-kit/a2a-reviewer/server.py",
    ]
    with log.open("wb") as stream:
        process = subprocess.Popen(
            command,
            cwd=REPO_ROOT,
            env=_agent_env(),
            stdout=stream,
            stderr=subprocess.STDOUT,
            start_new_session=True,
        )
    agent = ReferenceAgent(process=process, log=log)
    try:
        agent.wait_until_ready()
        yield agent
    finally:
        agent.stop()


@dataclass
class CountingProbe:
    """Delegate to the real card probe, recording one call per agent."""

    inner: AgentProbe
    calls: list[str] = field(default_factory=list)

    def skills(self, agent: Agent) -> frozenset[str]:
        self.calls.append(agent.id)
        return self.inner.skills(agent)


def feed(monkeypatch: pytest.MonkeyPatch, *commands: str) -> None:
    values = iter(commands)

    def fake_input(prompt: str = "") -> str:
        return next(values)

    monkeypatch.setattr("builtins.input", fake_input)


def query(env: dict[str, str], sql: str, params: tuple[object, ...] = ()) -> list[tuple]:
    connection = connect(Path(env["DOJO_DB_PATH"]))
    try:
        return [tuple(row) for row in connection.execute(sql, params)]
    finally:
        connection.close()


def test_the_example_is_reviewed_over_a2a(
    env: dict[str, str],
    reference_agent: ReferenceAgent,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys,
) -> None:
    source = copy_example(tmp_path, name="example-a2a")
    editor = DemoEditor(CORRECT_SHOUT)
    context = build_context()
    context.editor = editor
    try:
        assert main(["enroll", str(source)], context=context) == 0
        context.settings = context.settings_store.load()
        assert "Enrolled dojo example" in plain(capsys.readouterr().out)
        assert (source / ".venv").is_dir()

        feed(monkeypatch, "open", "check", "submit", "done")
        assert main([], context=context) == 0

        output = plain(capsys.readouterr().out)
        [solution] = editor.opened
        assert solution.name == "solution.py"
        assert "check exited 0" in output
        assert "Grade: 3 (pass)" in output
        assert "review · advisory, the grade stands" in output
        assert SUMMARY in output
        assert STRENGTH in output
        assert "Quality." in output and "0.80 / 1" in output

        [(attempt_id, agent_name, content)] = query(
            env, "SELECT attempt_id, agent, content FROM reviews"
        )
        [(attempt_session, grade, outcome)] = query(
            env, "SELECT session_id, grade, outcome FROM attempts"
        )
        assert (grade, outcome) == (3, "pass")
        assert agent_name == "reviewer/review"
        result = ReviewResult.model_validate_json(content)
        assert result.summary == SUMMARY
        assert result.strengths == (STRENGTH,)
        assert result.quality == 0.8
        assert query(env, "SELECT attempt_id FROM evidence") == [(attempt_id,)]

        [(purpose, provider, model, sha, latency, prompt_tokens, completion_tokens, session)] = (
            query(
                env,
                "SELECT purpose, provider, model, prompt_sha256, latency_ms, prompt_tokens, "
                "completion_tokens, session_id FROM ai_calls",
            )
        )
        assert (purpose, provider, model) == ("reviewer", "a2a", "reviewer/review")
        assert len(sha) == 64
        assert all(char in "0123456789abcdef" for char in sha)
        assert latency >= 0
        assert (prompt_tokens, completion_tokens) == (None, None)
        assert session == attempt_session

        assert query(env, "SELECT item_id, reps FROM cards") == [("shout", 1)]
        assert query(env, "SELECT evaluator_id, assurance, outcome FROM evidence") == [
            ("tests", "machine", "pass")
        ]

        assert main(["history"], context=context) == 0
        history = plain(capsys.readouterr().out)
        assert "Shout" in history
        assert "pass" in history
    finally:
        context.close()


def test_enrollment_with_the_agent_down_fails_and_keeps_the_files(
    env: dict[str, str], tmp_path: Path, capsys
) -> None:
    _require_port_free()
    source = copy_example(tmp_path, name="example-down")
    context = build_context()
    try:
        assert main(["enroll", str(source)], context=context) == 1

        output = plain(capsys.readouterr().out)
        assert "error:" in output
        assert "cannot verify A2A agent 'reviewer'" in output
        assert "cannot read the agent card" in output
        assert "not enrolled, the installed files are kept" in output
        link = Path(env["DOJO_CURRICULA_DIR"]) / "example"
        assert link.is_symlink()
        assert link.resolve() == source.resolve()
        assert (source / ".venv").is_dir()
        assert context.repo.curricula() == []
        assert context.settings_store.load().active_curriculum is None
    finally:
        context.close()


def test_a_stopped_agent_keeps_the_attempt_and_reports_review_unavailable(
    env: dict[str, str],
    reference_agent: ReferenceAgent,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys,
) -> None:
    source = copy_example(tmp_path, name="example-stopped")
    context = build_context()
    context.editor = DemoEditor(CORRECT_SHOUT)
    try:
        assert main(["enroll", str(source)], context=context) == 0
        context.settings = context.settings_store.load()
        capsys.readouterr()
        reference_agent.stop()

        feed(monkeypatch, "open", "check", "submit", "done")
        assert main([], context=context) == 0

        output = plain(capsys.readouterr().out)
        assert "check exited 0" in output
        assert "Grade: 3 (pass)" in output
        assert "review unavailable" in output
        assert query(env, "SELECT attempt_id FROM reviews") == []
        assert query(env, "SELECT purpose FROM ai_calls") == []
        assert query(env, "SELECT grade, outcome FROM attempts") == [(3, "pass")]
        assert query(env, "SELECT item_id, reps FROM cards") == [("shout", 1)]

        assert main(["history"], context=context) == 0
        assert "Shout" in plain(capsys.readouterr().out)
    finally:
        context.close()


def test_enrollment_rejects_a_missing_skill_after_one_card_fetch(
    env: dict[str, str],
    reference_agent: ReferenceAgent,
    tmp_path: Path,
    capsys,
) -> None:
    source = copy_example(tmp_path, name="example-missing-skill")
    manifest = (source / "curriculum.toml").read_text(encoding="utf-8")
    assert 'skill = "review"' in manifest
    (source / "curriculum.toml").write_text(
        manifest.replace('skill = "review"', 'skill = "missing"'), encoding="utf-8"
    )
    context = build_context()
    probe = CountingProbe(context.agent_probe)
    context.agent_probe = probe
    try:
        assert main(["enroll", str(source)], context=context) == 1

        output = plain(capsys.readouterr().out)
        assert "does not expose skill 'missing'" in output
        assert "available: review" in output
        assert probe.calls == ["reviewer"]
        link = Path(env["DOJO_CURRICULA_DIR"]) / "example"
        assert link.is_symlink()
        assert context.repo.curricula() == []
    finally:
        context.close()


def _agent_env() -> dict[str, str]:
    """Inherit `UV_CACHE_DIR` (and the rest of the suite environment) for the uv child."""
    return {**os.environ, "PYTHONUNBUFFERED": "1"}


def _require_port_free() -> None:
    if _port_open():
        pytest.fail(
            "port 8765 is already in use; stop the other dojo reference reviewer "
            "before running the real A2A tests"
        )


def _port_open() -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as client:
        client.settimeout(0.2)
        return client.connect_ex(("127.0.0.1", PORT)) == 0


def _card_ready() -> bool:
    try:
        with urllib.request.urlopen(CARD_URL, timeout=1.0) as response:
            return response.status == 200
    except OSError:
        return False

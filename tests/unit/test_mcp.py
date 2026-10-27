"""Offline tests for the stdio MCP adapter.

The fake server is launched with `sys.executable`; nothing here needs `uv run` or the
network. The real example server is covered by `test_example_server.py` and the phase demo.
"""

import subprocess
import sys
from dataclasses import replace
from pathlib import Path

import pytest

from dojo.adapters.mcp import McpAssessor, McpError, _server_env
from dojo.domain.catalog import Curriculum, Display, Evaluator, ServerSpec
from dojo.domain.ids import Assurance
from dojo.protocol.contracts import AssessmentRequest, SubmissionFile

FIXTURE = Path(__file__).resolve().parents[1] / "fixtures" / "mcp_server.py"
TOOLS = frozenset({"tests.run", "tests.text", "tests.malformed", "tests.extra", "tests.slow"})


def _curriculum(
    root: Path,
    *evaluators: Evaluator,
    command: tuple[str, ...] | None = None,
) -> Curriculum:
    return Curriculum(
        id="fixture",
        title="Fixture",
        version="0.1.0",
        source="local",
        license="CC0-1.0",
        root=root,
        manifest_hash="0" * 64,
        topics=(),
        items=(),
        evaluators=evaluators,
        display=Display(topic="Module", item="Exercise", outline="Path"),
        server=ServerSpec(command=command or (sys.executable, str(FIXTURE))),
        capabilities={},
        contracts=("assessment.v1",),
    )


def _evaluator(tool: str, *, timeout: float = 10.0, evaluator_id: str = "tests") -> Evaluator:
    return Evaluator(
        id=evaluator_id,
        tool=tool,
        assurance=Assurance.MACHINE,
        required=True,
        timeout_seconds=timeout,
    )


def _request(marker: str) -> AssessmentRequest:
    return AssessmentRequest(
        curriculum="fixture",
        item="shout",
        files=(SubmissionFile(path="solution.py", content=marker),),
        claims={},
    )


def test_tools_lists_the_server_tools(tmp_path: Path) -> None:
    assert McpAssessor().tools(_curriculum(tmp_path)) == TOOLS


def test_tools_raises_mcp_error_when_the_server_cannot_start(tmp_path: Path) -> None:
    curriculum = _curriculum(tmp_path, command=("no-such-binary-dojo-test",))

    with pytest.raises(McpError, match="cannot list tools"):
        McpAssessor().tools(curriculum)


def test_tools_raises_mcp_error_without_a_server(tmp_path: Path) -> None:
    curriculum = replace(_curriculum(tmp_path), server=None)

    with pytest.raises(McpError, match="declares no"):
        McpAssessor().tools(curriculum)


def test_assess_parses_structured_pass(tmp_path: Path) -> None:
    [result] = McpAssessor().assess(
        _curriculum(tmp_path), _request("PASS"), [_evaluator("tests.run")]
    )

    assert result.outcome == "pass"
    assert result.score == 1.0
    assert result.summary == "1/1 cases passed"
    assert result.details == {"cases": [{"ok": True}]}


def test_assess_parses_structured_fail(tmp_path: Path) -> None:
    [result] = McpAssessor().assess(
        _curriculum(tmp_path), _request("FAIL"), [_evaluator("tests.run")]
    )

    assert result.outcome == "fail"
    assert result.score == 0.0


def test_assess_parses_json_text_fallback(tmp_path: Path) -> None:
    [result] = McpAssessor().assess(
        _curriculum(tmp_path), _request("PASS"), [_evaluator("tests.text")]
    )

    assert result.outcome == "pass"
    assert result.score == 1.0


def test_assess_missing_tool_is_an_error(tmp_path: Path) -> None:
    [result] = McpAssessor().assess(
        _curriculum(tmp_path), _request("PASS"), [_evaluator("tests.missing")]
    )

    assert result.outcome == "error"
    assert "Unknown tool" in result.details["error"]


def test_assess_tool_error_is_an_error(tmp_path: Path) -> None:
    [result] = McpAssessor().assess(
        _curriculum(tmp_path), _request("ERROR"), [_evaluator("tests.run")]
    )

    assert result.outcome == "error"
    assert "Error executing tool tests.run" in result.details["error"]


def test_assess_timeout_is_an_error(tmp_path: Path) -> None:
    [result] = McpAssessor().assess(
        _curriculum(tmp_path), _request("PASS"), [_evaluator("tests.slow", timeout=0.2)]
    )

    assert result.outcome == "error"
    assert "timed out" in result.details["error"]


def test_assess_malformed_result_is_an_error(tmp_path: Path) -> None:
    [result] = McpAssessor().assess(
        _curriculum(tmp_path), _request("PASS"), [_evaluator("tests.malformed")]
    )

    assert result.outcome == "error"
    assert "malformed JSON" in result.details["error"]


def test_assess_rejects_extra_result_fields(tmp_path: Path) -> None:
    [result] = McpAssessor().assess(
        _curriculum(tmp_path), _request("PASS"), [_evaluator("tests.extra")]
    )

    assert result.outcome == "error"
    assert "assurance" in result.details["error"]


def test_assess_start_failure_returns_an_error_per_evaluator(tmp_path: Path) -> None:
    curriculum = _curriculum(
        tmp_path,
        _evaluator("tests.run", evaluator_id="first"),
        _evaluator("tests.text", evaluator_id="second"),
        command=("no-such-binary-dojo-test",),
    )

    results = McpAssessor().assess(curriculum, _request("PASS"), curriculum.evaluators)

    assert [result.outcome for result in results] == ["error", "error"]
    assert all(
        "cannot start the curriculum server" in result.details["error"] for result in results
    )
    assert [result.summary.split("'")[1] for result in results] == ["first", "second"]


def test_assess_keeps_evaluator_order_and_isolates_a_bad_one(tmp_path: Path) -> None:
    evaluators = [_evaluator("tests.run"), _evaluator("tests.malformed", evaluator_id="broken")]

    results = McpAssessor().assess(_curriculum(tmp_path, *evaluators), _request("PASS"), evaluators)

    assert [result.outcome for result in results] == ["pass", "error"]


def test_server_env_forwards_only_the_package_manager_allowlist(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    allowed = {
        "UV_CACHE_DIR": "/tmp/dojo-uv-cache",
        "UV_PYTHON_INSTALL_DIR": "/tmp/dojo-uv-python",
        "XDG_CACHE_HOME": "/tmp/dojo-xdg",
        "UV_OFFLINE": "1",
    }
    for name, value in allowed.items():
        monkeypatch.setenv(name, value)
    monkeypatch.setenv("DEEPSEEK_API_KEY", "do-not-leak")

    assert _server_env() == allowed


def test_sdk_is_not_imported_by_the_adapter() -> None:
    source = "import sys, dojo.adapters.mcp; print('mcp' in sys.modules)"

    completed = subprocess.run(
        [sys.executable, "-c", source], capture_output=True, text=True, check=False
    )

    assert completed.returncode == 0, completed.stderr
    assert completed.stdout.strip() == "False"

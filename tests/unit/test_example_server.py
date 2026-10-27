"""Tests for the example curriculum's private-case evaluator.

The pure `assess` function is called directly. One transport test starts the same server
with `sys.executable` (never `uv run`), so the tool name in the manifest is checked against
the tool the server actually registers.
"""

import importlib.util
import sys
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest

EXAMPLE = Path(__file__).resolve().parents[2] / "curriculum-kit" / "example"
SERVER = EXAMPLE / "server.py"
ITEMS = ("shout", "sum_evens", "dedupe")

CORRECT = {
    "shout": "def shout(text: str) -> str:\n    return text.upper()\n",
    "sum_evens": (
        "def sum_evens(numbers: list[int]) -> int:\n"
        "    return sum(number for number in numbers if number % 2 == 0)\n"
    ),
    "dedupe": (
        "def dedupe(items: list[str]) -> list[str]:\n    return list(dict.fromkeys(items))\n"
    ),
}

# Each of these passes every visible check.py case but misses one private case.
CHECK_ONLY = {
    "shout": (
        "def shout(text: str) -> str:\n"
        '    return text if text == "hello, world!" else text.upper()\n'
    ),
    "sum_evens": (
        "def sum_evens(numbers: list[int]) -> int:\n"
        "    if numbers == [0]:\n"
        "        return 1\n"
        "    return sum(number for number in numbers if number % 2 == 0)\n"
    ),
    "dedupe": (
        "def dedupe(items: list[str]) -> list[str]:\n"
        '    if items == ["b", "a", "b"]:\n'
        "        return items\n"
        "    return list(dict.fromkeys(items))\n"
    ),
}

PRIVATE_FAILURES = {
    "shout": ["hello, world!"],
    "sum_evens": [[0]],
    "dedupe": [["b", "a", "b"]],
}


def _load_server() -> Any:
    spec = importlib.util.spec_from_file_location("dojo_example_server", SERVER)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture(scope="module")
def example() -> Any:
    return _load_server()


def _submission(item: str, solution: str) -> dict[str, Any]:
    return {
        "contract": "assessment.v1",
        "curriculum": "example",
        "item": item,
        "files": [{"path": "solution.py", "content": solution}],
        "claims": {},
    }


@pytest.mark.parametrize("item", ITEMS)
def test_correct_submission_passes_every_private_case(example: Any, item: str) -> None:
    result = example.assess(_submission(item, CORRECT[item]))

    assert result["contract"] == "assessment.v1"
    assert result["outcome"] == "pass"
    assert result["score"] == 1.0
    cases = result["details"]["cases"]
    assert len(cases) > 3
    assert all(case["ok"] for case in cases)
    assert {case["function"] for case in cases} == {item}


@pytest.mark.parametrize("item", ITEMS)
def test_private_case_catches_a_check_only_solution(example: Any, item: str) -> None:
    result = example.assess(_submission(item, CHECK_ONLY[item]))

    assert result["outcome"] == "fail"
    assert 0.0 < result["score"] < 1.0
    cases = result["details"]["cases"]
    failures = [case for case in cases if not case["ok"]]
    assert [case["args"] for case in failures] == [PRIVATE_FAILURES[item]]
    assert failures[0]["error"].startswith("got ")


@pytest.mark.parametrize("item", ITEMS)
def test_starter_submission_fails_with_an_exception_per_case(example: Any, item: str) -> None:
    starter = (EXAMPLE / "content" / item / "workspace" / "solution.py").read_text(encoding="utf-8")

    result = example.assess(_submission(item, starter))

    assert result["outcome"] == "fail"
    assert result["score"] == 0.0
    assert all(not case["ok"] for case in result["details"]["cases"])
    assert all("NotImplementedError" in case["error"] for case in result["details"]["cases"])


def test_broken_submission_is_a_failed_case_not_a_server_error(example: Any) -> None:
    result = example.assess(_submission("shout", "def shout(:\n"))

    assert result["outcome"] == "fail"
    assert result["score"] == 0.0
    assert "cannot import solution.py" in result["details"]["cases"][0]["error"]


def test_missing_function_fails_every_case(example: Any) -> None:
    result = example.assess(_submission("shout", "value = 1\n"))

    assert result["outcome"] == "fail"
    assert "does not define shout()" in result["details"]["cases"][0]["error"]


def test_student_output_does_not_corrupt_the_result(example: Any) -> None:
    solution = "def shout(text: str) -> str:\n    print('noise')\n    return text.upper()\n"

    result = example.assess(_submission("shout", solution))

    assert result["outcome"] == "pass"


def test_unknown_item_is_a_valid_error_result(example: Any) -> None:
    result = example.assess(_submission("ghost", ""))

    assert result["outcome"] == "error"
    assert result["score"] is None
    assert "ghost" in result["details"]["error"]


def test_manifest_tool_is_served_and_assesses_a_submission(example: Any) -> None:
    from dojo.adapters.mcp import McpAssessor
    from dojo.domain.catalog import ServerSpec
    from dojo.protocol.contracts import AssessmentRequest
    from dojo.protocol.manifest import load_manifest

    curriculum = replace(
        load_manifest(EXAMPLE),
        server=ServerSpec(command=(sys.executable, str(SERVER))),
    )
    assessor = McpAssessor()
    request = AssessmentRequest.model_validate(_submission("shout", CORRECT["shout"]))

    assert assessor.tools(curriculum) == frozenset({"tests.run"})
    [result] = assessor.assess(curriculum, request, curriculum.evaluators)

    assert result.outcome == "pass"
    assert result.score == 1.0

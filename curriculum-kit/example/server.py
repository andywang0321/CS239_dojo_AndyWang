"""The example curriculum's evaluator: private cases behind the `tests.run` tool.

`assess` is pure enough to unit-test without a server. It writes the submitted files into
a temporary directory, runs the private cases in a fresh interpreter (so a broken
submission cannot take the server down), and turns the JSON report into an
`assessment.v1` result. An exception in the student's code fails a case; the server only
reports an error when the request names an unknown item or the runner cannot produce a
report.
"""

import json
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

from mcp.server.mcpserver import MCPServer

RUNNER_TIMEOUT_SECONDS = 10.0

type Case = tuple[list[Any], Any]

# The first cases are the visible check.py cases; the rest are private.
CASES: dict[str, tuple[str, tuple[Case, ...]]] = {
    "shout": (
        "shout",
        (
            (["dojo"], "DOJO"),
            ([""], ""),
            (["mixed Case"], "MIXED CASE"),
            (["hello, world!"], "HELLO, WORLD!"),
            (["ß"], "SS"),
        ),
    ),
    "sum_evens": (
        "sum_evens",
        (
            ([[]], 0),
            ([[1, 2, 3, 4]], 6),
            ([[-2, 5, -4]], -6),
            ([[0]], 0),
            ([[1, 3, 5]], 0),
            ([[2, 2]], 4),
        ),
    ),
    "dedupe": (
        "dedupe",
        (
            ([[]], []),
            ([["a", "b", "a"]], ["a", "b"]),
            ([["x", "x", "x"]], ["x"]),
            ([["b", "a", "b"]], ["b", "a"]),
            ([["a", "b", "c", "a", "b"]], ["a", "b", "c"]),
        ),
    ),
}


def assess(request: dict[str, Any]) -> dict[str, Any]:
    """Return one `assessment.v1` verdict for a submitted workspace snapshot."""
    item = request.get("item")
    spec = CASES.get(item) if isinstance(item, str) else None
    if spec is None:
        return _error_result(f"unknown item {item!r}")
    function, cases = spec
    with tempfile.TemporaryDirectory(prefix="dojo-example-") as directory:
        root = Path(directory).resolve()
        _write_files(root, request.get("files"))
        report = _run_cases(root, function, cases)
    if "error" in report:
        return _error_result(str(report["error"]))
    outcomes = _case_outcomes(function, cases, report)
    passed = sum(1 for outcome in outcomes if outcome["ok"])
    total = len(outcomes)
    return {
        "contract": "assessment.v1",
        "outcome": "pass" if passed == total else "fail",
        "score": passed / total,
        "summary": f"{passed}/{total} private cases passed",
        "details": {"cases": outcomes},
    }


def _write_files(root: Path, files: object) -> None:
    if not isinstance(files, list):
        return
    for entry in files:
        if not isinstance(entry, dict):
            continue
        path = entry.get("path")
        content = entry.get("content")
        if not isinstance(path, str) or not isinstance(content, str):
            continue
        target = (root / path).resolve()
        if target == root or root not in target.parents:
            continue
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding="utf-8")


def _run_cases(root: Path, function: str, cases: tuple[Case, ...]) -> dict[str, Any]:
    (root / "_runner.py").write_text(_RUNNER, encoding="utf-8")
    payload = {
        "function": function,
        "cases": [{"args": args, "expected": expected} for args, expected in cases],
    }
    try:
        completed = subprocess.run(
            [sys.executable, "_runner.py"],
            cwd=root,
            input=json.dumps(payload),
            capture_output=True,
            text=True,
            timeout=RUNNER_TIMEOUT_SECONDS,
            check=False,
        )
    except subprocess.TimeoutExpired:
        return {"failure": f"the private cases timed out after {RUNNER_TIMEOUT_SECONDS:g}s"}
    except OSError as exc:
        return {"error": f"cannot start the private-case runner: {exc}"}
    if completed.returncode != 0:
        detail = (completed.stderr or completed.stdout or "no output").strip()
        return {"failure": f"the submission ended the runner: {detail}"}
    try:
        report = json.loads(completed.stdout)
    except json.JSONDecodeError as exc:
        return {"error": f"the private-case runner returned invalid JSON: {exc}"}
    if not isinstance(report, dict) or not isinstance(report.get("cases"), list):
        return {"error": "the private-case runner returned an unexpected result"}
    return report


def _case_outcomes(
    function: str, cases: tuple[Case, ...], report: dict[str, Any]
) -> list[dict[str, Any]]:
    records = report.get("cases")
    failure = report.get("failure")
    outcomes: list[dict[str, Any]] = []
    for index, (args, expected) in enumerate(cases):
        record = records[index] if isinstance(records, list) and index < len(records) else {}
        ok = isinstance(record, dict) and record.get("ok") is True
        outcome: dict[str, Any] = {
            "function": function,
            "args": args,
            "expected": expected,
            "ok": ok,
        }
        if not ok:
            detail = record.get("error") if isinstance(record, dict) else None
            outcome["error"] = str(detail or failure or "the case did not pass")
        outcomes.append(outcome)
    return outcomes


def _error_result(summary: str) -> dict[str, Any]:
    return {
        "contract": "assessment.v1",
        "outcome": "error",
        "score": None,
        "summary": summary,
        "details": {"error": summary},
    }


_RUNNER = """\
import contextlib
import importlib.util
import io
import json
import sys


def load_solution():
    spec = importlib.util.spec_from_file_location("solution", "solution.py")
    if spec is None or spec.loader is None:
        raise ImportError("cannot load solution.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def run_case(function, args, expected):
    try:
        with contextlib.redirect_stdout(io.StringIO()):
            got = function(*args)
    except BaseException as exc:
        return {"ok": False, "error": f"{type(exc).__name__}: {exc}"}
    try:
        matches = got == expected
    except BaseException as exc:
        return {"ok": False, "error": f"comparison raised {type(exc).__name__}: {exc}"}
    if not matches:
        return {"ok": False, "error": f"got {got!r}, expected {expected!r}"}
    return {"ok": True, "error": None}


def main():
    request = json.loads(sys.stdin.read())
    cases = request["cases"]
    try:
        with contextlib.redirect_stdout(io.StringIO()):
            module = load_solution()
    except BaseException as exc:
        error = f"cannot import solution.py: {type(exc).__name__}: {exc}"
        print(json.dumps({"cases": [{"ok": False, "error": error} for _ in cases]}))
        return
    function = getattr(module, request["function"], None)
    if not callable(function):
        error = f"solution.py does not define {request['function']}()"
        print(json.dumps({"cases": [{"ok": False, "error": error} for _ in cases]}))
        return
    results = [run_case(function, case["args"], case["expected"]) for case in cases]
    print(json.dumps({"cases": results}))


if __name__ == "__main__":
    main()
"""


server = MCPServer("example")


@server.tool(name="tests.run")
def tests_run(request: dict[str, Any]) -> dict[str, Any]:
    return assess(request)


if __name__ == "__main__":
    server.run()

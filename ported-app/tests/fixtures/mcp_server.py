"""A fake stdio MCP server for the adapter tests.

The real example server uses `uv run` and is exercised by the phase demo; this fixture is
launched with `sys.executable` so the unit tests stay offline and fast. It intentionally
covers each way a tool can answer: structured content, JSON text, malformed text, extra
fields and a very slow call.
"""

import json
import time
from typing import Any

from mcp.server.mcpserver import MCPServer
from mcp.types import CallToolResult, TextContent

server = MCPServer("fake", log_level="CRITICAL")


def _marker(request: dict[str, Any]) -> str:
    files = request.get("files")
    if not isinstance(files, list):
        return ""
    return " ".join(str(entry.get("content", "")) for entry in files if isinstance(entry, dict))


def _text_result(payload: dict[str, Any] | str) -> CallToolResult:
    text = payload if isinstance(payload, str) else json.dumps(payload)
    return CallToolResult(content=[TextContent(type="text", text=text)])


def _result(outcome: str, passed: int, total: int) -> dict[str, Any]:
    return {
        "contract": "assessment.v1",
        "outcome": outcome,
        "score": passed / total,
        "summary": f"{passed}/{total} cases passed",
        "details": {"cases": [{"ok": index < passed} for index in range(total)]},
    }


@server.tool(name="tests.run")
def run(request: dict[str, Any]) -> dict[str, Any]:
    if "ERROR" in _marker(request):
        raise RuntimeError("the fake evaluator crashed")
    if "PASS" in _marker(request):
        return _result("pass", 1, 1)
    return _result("fail", 0, 1)


@server.tool(name="tests.text")
def text(request: dict[str, Any]) -> CallToolResult:
    return _text_result(_result("pass", 1, 1))


@server.tool(name="tests.malformed")
def malformed(request: dict[str, Any]) -> CallToolResult:
    return _text_result("this is not JSON")


@server.tool(name="tests.extra")
def extra(request: dict[str, Any]) -> dict[str, Any]:
    return {**_result("pass", 1, 1), "assurance": "machine"}


@server.tool(name="tests.slow")
def slow(request: dict[str, Any]) -> CallToolResult:
    time.sleep(2.0)
    return _text_result(_result("pass", 1, 1))


if __name__ == "__main__":
    server.run()

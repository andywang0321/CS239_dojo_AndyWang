"""The MCP tool plane: probe a curriculum's server and call its evaluator tools.

One stdio server is started per assessment; each evaluator names one tool. The adapter is
synchronous at the port boundary and runs the SDK's async client with `asyncio.run`. The
SDK imports are lazy, so `dojo --help` never pays for them.
"""

import asyncio
import json
import os
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

lazy from mcp import Client
lazy from mcp.client.stdio import StdioServerParameters
lazy from mcp.types import CallToolResult

from policy_port.adapter import assess_context, evaluator_gate

from dojo.domain.catalog import Curriculum, Evaluator, ServerSpec
from dojo.protocol.contracts import AssessmentRequest, AssessmentResult

HANDSHAKE_TIMEOUT_SECONDS = 120.0


class McpError(Exception):
    """A curriculum's MCP server cannot start or answer a tool listing."""


class McpAssessor:
    """The `Assessor` and `ToolProbe` ports over a stdio MCP server."""

    def tools(self, curriculum: Curriculum) -> frozenset[str]:
        try:
            return asyncio.run(self._tools(curriculum))
        except McpError:
            raise
        except Exception as exc:
            raise McpError(f"cannot list tools for {curriculum.id!r}: {_reason(exc)}") from exc

    async def _tools(self, curriculum: Curriculum) -> frozenset[str]:
        server = _server(curriculum)
        async with Client(
            _parameters(server, curriculum.root),
            read_timeout_seconds=HANDSHAKE_TIMEOUT_SECONDS,
        ) as client:
            listing = await client.list_tools()
        return frozenset(tool.name for tool in listing.tools)

    def assess(
        self,
        curriculum: Curriculum,
        request: AssessmentRequest,
        evaluators: Sequence[Evaluator],
    ) -> list[AssessmentResult]:
        try:
            return asyncio.run(self._assess(curriculum, request, evaluators))
        except Exception as exc:
            reason = f"cannot start the curriculum server: {_reason(exc)}"
            return [_error(evaluator, reason) for evaluator in evaluators]

    @assess_context
    async def _assess(
        self,
        curriculum: Curriculum,
        request: AssessmentRequest,
        evaluators: Sequence[Evaluator],
    ) -> list[AssessmentResult]:
        server = _server(curriculum)
        arguments = {"request": request.model_dump(mode="json")}
        results: list[AssessmentResult] = []
        async with Client(
            _parameters(server, curriculum.root),
            read_timeout_seconds=HANDSHAKE_TIMEOUT_SECONDS,
        ) as client:
            for evaluator in evaluators:
                results.append(await _evaluate(client, evaluator, arguments))
        return results


@evaluator_gate
async def _evaluate(
    client: Client, evaluator: Evaluator, arguments: dict[str, Any]
) -> AssessmentResult:
    try:
        result = await client.call_tool(
            evaluator.tool,
            arguments,
            read_timeout_seconds=evaluator.timeout_seconds,
        )
        return _parse(result)
    except Exception as exc:
        return _error(evaluator, _reason(exc))


def _parse(result: CallToolResult) -> AssessmentResult:
    if result.is_error:
        raise _ToolResultError(_text(result) or "the tool returned an error")
    structured = result.structured_content
    if isinstance(structured, Mapping):
        return AssessmentResult.model_validate(structured)
    text = _text(result)
    if not text:
        raise _ToolResultError("the tool returned neither structured content nor text")
    try:
        payload = json.loads(text)
    except json.JSONDecodeError as exc:
        raise _ToolResultError(f"the tool returned malformed JSON: {exc}") from exc
    return AssessmentResult.model_validate(payload)


def _text(result: CallToolResult) -> str:
    parts = (getattr(part, "text", None) for part in result.content)
    return "".join(part for part in parts if isinstance(part, str))


class _ToolResultError(Exception):
    """A tool result that cannot be read as an `assessment.v1` verdict."""


def _error(evaluator: Evaluator, reason: str) -> AssessmentResult:
    return AssessmentResult(
        outcome="error",
        summary=f"evaluator {evaluator.id!r} failed: {reason}",
        details={"error": reason},
    )


def _server(curriculum: Curriculum) -> ServerSpec:
    if curriculum.server is None:
        raise McpError(f"curriculum {curriculum.id!r} declares no [server]")
    return curriculum.server


def _parameters(server: ServerSpec, root: Path) -> StdioServerParameters:
    return StdioServerParameters(
        command=server.command[0],
        args=list(server.command[1:]),
        cwd=root,
        env=_server_env(),
    )


def _server_env() -> dict[str, str]:
    """Only package-manager settings a curriculum server may inherit, never secrets."""
    names = ("UV_CACHE_DIR", "UV_PYTHON_INSTALL_DIR", "XDG_CACHE_HOME", "UV_OFFLINE")
    return {name: os.environ[name] for name in names if name in os.environ}


def _reason(error: Exception) -> str:
    return str(error) or type(error).__name__

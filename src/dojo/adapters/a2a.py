"""The A2A client adapter over the official SDK (protocol v1.0, protobuf types).

Both ports are synchronous; each call runs the SDK's async client on a private event
loop. The SDK stays lazy, and no HTTP client exists before a call. Failures are values.
"""

import asyncio
import hashlib
import time
from collections.abc import AsyncIterator, Iterable

lazy import httpx
lazy from a2a.client import A2ACardResolver, ClientConfig, create_client
lazy from a2a.helpers import get_artifact_text, get_message_text, new_text_message
lazy from a2a.types import AgentCard, Artifact, Role, SendMessageRequest, StreamResponse, TaskState

from dojo.app.a2a import A2AReviewOutcome, A2AUnavailable
from dojo.domain.catalog import Agent
from dojo.protocol.contracts import ReviewRequest, ReviewResult

REVIEW_TIMEOUT_SECONDS = 180.0
_FAILED_STATES = frozenset({"failed", "canceled", "rejected", "input_required", "auth_required"})
_PENDING_STATES = frozenset({"submitted", "working"})


class A2AClientAdapter:
    """The `AgentProbe` and `A2AReviewer` ports over the official SDK client."""

    def skills(self, agent: Agent) -> frozenset[str]:
        try:
            return asyncio.run(self._skills(agent))
        except Exception as exc:
            raise A2AUnavailable(
                f"cannot read the agent card at {agent.url}: {_reason(exc)}"
            ) from exc

    async def _skills(self, agent: Agent) -> frozenset[str]:
        async with asyncio.timeout(REVIEW_TIMEOUT_SECONDS), _http() as http:
            card = await _card(http, agent)
        return frozenset(skill.id for skill in card.skills)

    def review(self, agent: Agent, skill: str, request: ReviewRequest) -> A2AReviewOutcome:
        payload = request.model_dump_json()
        fingerprint = hashlib.sha256(payload.encode("utf-8")).hexdigest()
        started = time.monotonic()
        result: ReviewResult | None = None
        error: str | None = None
        try:
            result = asyncio.run(self._review(agent, skill, payload))
        except A2AUnavailable as exc:
            error = str(exc)
        except Exception as exc:
            error = f"the review failed: {_reason(exc)}"
        return A2AReviewOutcome(
            result=result,
            error=error,
            latency_ms=round((time.monotonic() - started) * 1000),
            prompt_sha256=fingerprint,
            agent=agent.id,
            skill=skill,
        )

    async def _review(self, agent: Agent, skill: str, payload: str) -> ReviewResult:
        async with asyncio.timeout(REVIEW_TIMEOUT_SECONDS), _http() as http:
            card = await _card(http, agent)
            _require_skill(card, agent, skill)
            client = await create_client(card, ClientConfig(httpx_client=http))
            message = new_text_message(payload, role=Role.ROLE_USER, media_type="application/json")
            texts, problem = await _collect(
                client.send_message(SendMessageRequest(message=message))
            )
        if problem is not None:
            raise A2AUnavailable(problem)
        return _parse(texts)


def _http() -> httpx.AsyncClient:
    return httpx.AsyncClient(timeout=httpx.Timeout(REVIEW_TIMEOUT_SECONDS))


async def _card(http: httpx.AsyncClient, agent: Agent) -> AgentCard:
    return await A2ACardResolver(http, agent.url).get_agent_card()


def _require_skill(card: AgentCard, agent: Agent, skill: str) -> None:
    available = frozenset(item.id for item in card.skills)
    if skill not in available:
        offered = ", ".join(sorted(available)) or "none"
        raise A2AUnavailable(
            f"A2A agent {agent.id!r} does not expose skill {skill!r} (available: {offered})"
        )


async def _collect(
    chunks: AsyncIterator[StreamResponse],
) -> tuple[tuple[str, ...], str | None]:
    """Gather candidate result texts; a terminal failure or unfinished task is an error."""
    artifacts: list[str] = []
    message = ""
    status = ""
    state = ""
    async for chunk in chunks:
        if chunk.HasField("task"):
            state = _state_name(chunk.task.status.state)
            artifacts.extend(_artifact_texts(chunk.task.artifacts))
        elif chunk.HasField("artifact_update"):
            artifacts.extend(_artifact_texts([chunk.artifact_update.artifact]))
        elif chunk.HasField("message"):
            message = get_message_text(chunk.message) or message
        elif chunk.HasField("status_update"):
            state = _state_name(chunk.status_update.status.state)
            if chunk.status_update.status.HasField("message"):
                status = get_message_text(chunk.status_update.status.message) or status
    if state in _FAILED_STATES:
        return (), f"the A2A task ended in state {state}"
    if state in _PENDING_STATES:
        return (), "the A2A task did not complete"
    texts = tuple(reversed(artifacts)) + tuple(text for text in (message, status) if text.strip())
    return texts, None


def _artifact_texts(artifacts: Iterable[Artifact]) -> list[str]:
    return [text for artifact in artifacts if (text := get_artifact_text(artifact))]


def _parse(texts: tuple[str, ...]) -> ReviewResult:
    problem = "the A2A agent returned no text"
    for text in texts:
        try:
            return ReviewResult.model_validate_json(text)
        except ValueError as exc:
            problem = f"invalid review JSON: {str(exc).splitlines()[0]}"
    raise A2AUnavailable(problem)


def _state_name(state: TaskState) -> str:
    return TaskState.Name(state).removeprefix("TASK_STATE_").lower()


def _reason(error: Exception) -> str:
    if isinstance(error, TimeoutError):
        return f"timed out after {REVIEW_TIMEOUT_SECONDS:g}s"
    return str(error) or type(error).__name__

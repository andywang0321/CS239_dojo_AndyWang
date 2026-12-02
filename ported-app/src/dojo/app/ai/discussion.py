"""The post-solve discussion: the reviewer answers follow-ups, without an audit.

This is not the tutor. There is no hint ladder and no leak audit; the solver has already
submitted, and the conversation is about understanding the review and the solution. The
agent gets the submitted files, evidence, grade, claims and its prior review.
"""

from dataclasses import dataclass
from pathlib import Path

from dojo.app.ai.discussion_context import DiscussionView, discussion_messages
from dojo.app.ai.request import prompt_sha256, request_for
from dojo.app.ai.spec import AgentSpec, AgentUnavailable
from dojo.app.llm import Chat, ChatError, ChatReply
from dojo.domain.catalog import Capability, Curriculum
from dojo.domain.settings import Settings
from dojo.protocol.paths import PathProblem, resolve_inside

DEFAULT_DISCUSSION_PROMPT = """\
You are the reviewer in a post-solve discussion with a programming student. The engine
gives you the statement, the submitted solution, the evidence, the grade, the student's
claims and the review you already wrote, followed by the conversation.

The solution is already graded and the review is advisory. This conversation is for
understanding: answer follow-ups about the approach, the evidence, the complexity and the
trade-offs. You may explain code or show a short illustrative snippet, but do not silently
rewrite the student's solution or change the grade. Be concrete, concise and use Markdown.
If the student is wrong, say so and ground the correction in the submitted code or the
evidence. Never invent hidden tests or a reference solution.
"""


@dataclass(frozen=True, slots=True)
class DiscussionOutcome:
    text: str
    error: str | None
    reply: ChatReply | None
    prompt_sha256: str | None


def resolve_discussion_spec(curriculum: Curriculum, settings: Settings) -> AgentSpec:
    """Resolve the optional `discuss` capability, or use the generic discussion prompt."""
    capability = curriculum.capabilities.get("discuss")
    if capability is not None and capability.impl not in {"llm", "default"}:
        raise AgentUnavailable(
            f"capability 'discuss' uses {capability.impl!r}, which is not available"
        )
    system = _prompt(curriculum, capability)
    model_key = capability.model if capability is not None and capability.model else "reviewer"
    return AgentSpec(
        capability="discuss",
        purpose="reviewer",
        system=system,
        model=settings.models.get(model_key, settings.model),
        hint_policy=None,
        json=False,
    )


def discuss(spec: AgentSpec, view: DiscussionView, chat: Chat) -> DiscussionOutcome:
    messages = discussion_messages(spec.system, view)
    fingerprint = prompt_sha256(messages)
    try:
        reply = chat.complete(request_for(spec, messages))
    except ChatError as exc:
        return DiscussionOutcome(text="", error=str(exc), reply=None, prompt_sha256=None)
    if not reply.text.strip():
        return DiscussionOutcome(
            text="",
            error="the reviewer returned an empty answer",
            reply=reply,
            prompt_sha256=fingerprint,
        )
    return DiscussionOutcome(
        text=reply.text.strip(), error=None, reply=reply, prompt_sha256=fingerprint
    )


def _prompt(curriculum: Curriculum, capability: Capability | None) -> str:
    if capability is None or capability.prompt is None:
        return DEFAULT_DISCUSSION_PROMPT
    try:
        path: Path = resolve_inside(curriculum.root, capability.prompt)
        text = path.read_text(encoding="utf-8").strip()
    except (PathProblem, OSError, UnicodeDecodeError) as exc:
        raise AgentUnavailable(
            f"discussion prompt {capability.prompt!r} cannot be read: {exc}"
        ) from exc
    if not text:
        raise AgentUnavailable(f"discussion prompt {capability.prompt!r} is empty")
    return text

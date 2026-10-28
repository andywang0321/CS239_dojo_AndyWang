"""The topic teacher: one call, no audit, and never the item statement."""

from dataclasses import dataclass

from dojo.app.ai.context import TeacherView, teacher_messages
from dojo.app.ai.request import prompt_sha256, request_for
from dojo.app.ai.spec import AgentSpec
from dojo.app.llm import Chat, ChatError, ChatReply


@dataclass(frozen=True, slots=True)
class TeacherReply:
    """The teacher's text, or a typed error the learn loop prints and keeps."""

    text: str
    reply: ChatReply | None
    error: str | None
    prompt_sha256: str | None


def reply(spec: AgentSpec, view: TeacherView, chat: Chat) -> TeacherReply:
    """Teach the topic; an unavailable teacher is a value the learn loop prints and keeps."""
    messages = teacher_messages(spec.system, view)
    fingerprint = prompt_sha256(messages)
    try:
        response = chat.complete(request_for(spec, messages))
    except ChatError as exc:
        return TeacherReply("", None, f"the teacher is unavailable: {exc}", None)
    return TeacherReply(response.text.strip(), response, None, fingerprint)

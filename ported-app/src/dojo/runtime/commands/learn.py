"""The `learn>` loop: a topic teacher that is never shown the exercise.

The practice session is abandoned before the loop opens, so the teacher sees only the
curriculum title, the topic and a compact learner summary. The transcript is in memory
for this loop; each answered question leaves an `AiCall` with the abandoned session id.
"""

from datetime import UTC, datetime

from dojo.app.ai.context import TeacherView
from dojo.app.ai.spec import AgentSpec, AgentUnavailable, resolve_spec
from dojo.app.ai.teacher import reply
from dojo.app.llm import ChatMessage
from dojo.domain.catalog import Curriculum, Topic
from dojo.domain.learning import Session
from dojo.domain.progress import build_progress
from dojo.runtime.commands import provenance
from dojo.runtime.compose import Context
from dojo.ui import agent as view
from dojo.ui.console import read


def resolve(context: Context, curriculum: Curriculum) -> AgentSpec | None:
    """Resolve the teacher before the caller abandons anything; unavailable stays put."""
    try:
        return resolve_spec(curriculum, "instruct", context.settings)
    except AgentUnavailable as exc:
        view.ai_unavailable(str(exc))
        return None


def run(
    context: Context, curriculum: Curriculum, topic: Topic, session: Session, spec: AgentSpec
) -> bool:
    """Run the loop; `True` means the student asked to practise again."""
    view.learn_intro(curriculum, topic, _learner_summary(context, curriculum))
    turns: list[ChatMessage] = []
    while True:
        try:
            text = read("learn> ").strip()
        except EOFError:
            view.learn_ended()
            return False
        except KeyboardInterrupt:
            raise
        match text.lower():
            case "practice":
                view.practice_again()
                return True
            case "done" | "quit":
                view.learn_ended()
                return False
            case "help" | "":
                view.learn_help()
            case _:
                _ask(context, curriculum, topic, session, spec, turns, text)


def _ask(
    context: Context,
    curriculum: Curriculum,
    topic: Topic,
    session: Session,
    spec: AgentSpec,
    turns: list[ChatMessage],
    question: str,
) -> None:
    turns.append(ChatMessage("user", question))
    outcome = reply(
        spec,
        TeacherView(
            curriculum_title=curriculum.title,
            topic_title=topic.title,
            topic_summary=topic.summary,
            learner_summary=_learner_summary(context, curriculum),
            turns=tuple(turns),
        ),
        context.chat,
    )
    if outcome.reply is None or outcome.prompt_sha256 is None:
        view.teacher_failed(outcome.error or "the teacher returned no answer")
        return
    now = datetime.now(UTC)
    provenance.record(
        context.repo, session.id, "teacher", outcome.reply, outcome.prompt_sha256, now
    )
    turns.append(ChatMessage("assistant", outcome.text))
    view.teacher_answer(outcome.text, topic.title)


def _learner_summary(context: Context, curriculum: Curriculum) -> str:
    now = datetime.now(UTC)
    progress = build_progress(curriculum, context.repo.cards(curriculum.id), now)
    grades = [
        "not graded" if record.grade is None else f"{record.grade}/4"
        for record in context.repo.history(5)
        if record.curriculum == curriculum.id
    ]
    recent = ", ".join(grades) if grades else "none yet"
    return (
        f"{progress.done}/{progress.total} exercises done. Recent grades, newest first: {recent}."
    )

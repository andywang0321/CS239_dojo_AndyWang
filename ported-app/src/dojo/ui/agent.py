"""The agent views: tutor, teacher, the learn loop and honest withheld text.

Agent answers are Markdown because models write Markdown; they are rendered inside a
rounded panel so bullets wrap and code, bold and italics read well.
"""

from policy_port.adapter import display_gate

from rich.console import Group, RenderableType
from rich.text import Text
lazy from rich.markdown import Markdown

from dojo.domain.catalog import Curriculum, Topic
from dojo.ui.console import hint, panel

LEARN_COMMANDS = "practice · done · quit · help"


@display_gate
def answer(text: str, level: int, level_name: str) -> None:
    panel(Markdown(text), title=f"tutor · level {level} ({level_name})", border_style="blue")


def withheld(reason: str, *, audit_failed: bool) -> None:
    title = "tutor · withheld (leak check failed)" if audit_failed else "tutor · withheld"
    panel(
        Group(
            Text(f"The answer was not shown: {reason}"),
            Text("The hint level is unchanged. Ask again, or type `help`.", style="dim"),
        ),
        title=title,
        border_style="yellow",
    )


def ai_unavailable(reason: str) -> None:
    panel(
        Group(
            Text(f"AI unavailable: {reason}", style="yellow"),
            Text(
                "The session continues; `check`, `submit`, `learn` and `quit` still work.",
                style="dim",
            ),
        ),
        title="agents",
        border_style="yellow",
    )


def discussion_intro() -> None:
    panel(
        Text(
            "The submission is graded. Ask the reviewer about the approach, the evidence "
            "or the trade-offs; use `polish` to revise and submit again, or `done` to finish.",
            style="dim",
        ),
        title="discussion · reviewer",
        border_style="magenta",
    )
    hint("polish · done · help")


def discussion_answer(text: str) -> None:
    panel(Markdown(text), title="reviewer · discussion", border_style="magenta")


def discussion_failed(reason: str) -> None:
    panel(
        Group(
            Text(f"reviewer unavailable: {reason}", style="yellow"),
            Text("`polish` and `done` still work.", style="dim"),
        ),
        title="discussion",
        border_style="yellow",
    )


def polishing() -> None:
    panel(
        Text(
            "Polish mode: edit solution.py, `check`, then `submit` to return to the "
            "reviewer. The reviewer is your agent here; there is no hint ladder.",
            style="dim",
        ),
        title="polishing",
        border_style="magenta",
    )


def finished() -> None:
    panel(Text("Session complete.", style="green"), title="done", border_style="green")


def learn_intro(curriculum: Curriculum, topic: Topic, learner_summary: str) -> None:
    body: list[RenderableType] = []
    if topic.summary:
        body.append(Markdown(topic.summary))
    body.append(Text(learner_summary, style="dim"))
    panel(
        Group(*body),
        title=f"learn · {curriculum.title} · {topic.title}",
        border_style="blue",
    )
    learn_help()


def learn_help() -> None:
    hint(LEARN_COMMANDS)


def teacher_answer(text: str, topic_title: str) -> None:
    panel(Markdown(text), title=f"teacher · {topic_title}", border_style="blue")


def teacher_failed(reason: str) -> None:
    panel(
        Group(
            Text(f"teacher unavailable: {reason}", style="yellow"),
            Text(
                "The learn loop continues; `practice`, `done` and `quit` still work.", style="dim"
            ),
        ),
        title="teacher",
        border_style="yellow",
    )


def practice_again() -> None:
    panel(Text("Starting a fresh practice session.", style="dim"))


def learn_ended() -> None:
    panel(Text("Left learn. The practice session was already abandoned.", style="dim"))

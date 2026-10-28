"""The agent views: the tutor answer, the learn loop and honest withheld text.

Rich provides layout, not semantics. Markup is off; agent answers are Markdown because
the model writes Markdown, and the title says which role spoke and at which hint level.
"""

lazy from rich.markdown import Markdown

from dojo.domain.catalog import Curriculum, Topic
from dojo.ui.console import console


def answer(text: str, level: int, level_name: str) -> None:
    view = console()
    view.print(f"tutor · level {level} ({level_name})", style="dim")
    view.print(Markdown(text))


def withheld(reason: str, *, audit_failed: bool) -> None:
    view = console()
    title = "tutor · withheld (leak check failed)" if audit_failed else "tutor · withheld"
    view.print(title, style="yellow")
    view.print(f"The answer was not shown: {reason}")
    view.print("The hint level is unchanged. Ask again, or type `help`.")


def ai_unavailable(reason: str) -> None:
    view = console()
    view.print(f"AI unavailable: {reason}", style="yellow")
    view.print("The session continues; `check`, `submit`, `learn` and `quit` still work.")


def learn_intro(curriculum: Curriculum, topic: Topic, learner_summary: str) -> None:
    view = console()
    view.print(f"learn · {curriculum.title} · {topic.title}")
    if topic.summary:
        view.print(Markdown(topic.summary))
    view.print(learner_summary)
    learn_help()


def learn_help() -> None:
    view = console()
    view.print("Learn commands:")
    view.print("  practice   go back to a fresh practice session")
    view.print("  done       leave the teacher loop")
    view.print("  quit       leave the teacher loop")
    view.print("  help       this list")
    view.print("Any other text asks the topic teacher; it never sees this exercise.")


def teacher_answer(text: str, topic_title: str) -> None:
    view = console()
    view.print(f"teacher · {topic_title}", style="dim")
    view.print(Markdown(text))


def teacher_failed(reason: str) -> None:
    view = console()
    view.print(f"teacher unavailable: {reason}", style="yellow")
    view.print("The learn loop continues; `practice`, `done` and `quit` still work.")


def practice_again() -> None:
    console().print("Starting a fresh practice session.")


def learn_ended() -> None:
    console().print("Left learn. The practice session was already abandoned.")

"""The practice-session views: statement, check output, submission and commands.

The statement is Markdown because that is how a curriculum writes it; a check's stdout
and stderr are printed as they are. Every view is a rounded panel; the command hint is
one dim dot-separated line.
"""

from pathlib import Path

from rich.console import Group, RenderableType
from rich.text import Text
lazy from rich.markdown import Markdown
lazy from rich.table import Table

from dojo.app.ports import CommandResult
from dojo.app.submit import SubmissionResult
from dojo.domain.catalog import Curriculum, Item, ReflectionQuestion
from dojo.domain.learning import Card
from dojo.domain.progress import Progress
from dojo.ui.console import hint, panel

COMMANDS = "open · check · submit · learn · quit · statement · help"
DISCUSSION_COMMANDS = "polish · done · statement · help"
POLISH_COMMANDS = "open · check · submit · done · statement · help"


def statement(curriculum: Curriculum, item: Item, text: str, commands: str = COMMANDS) -> None:
    panel(Markdown(text), title=f"{curriculum.title} · {item.title}")
    hint(commands)


def check(result: CommandResult) -> None:
    if result.timed_out:
        status = Text("check timed out", style="bold yellow")
        border = "yellow"
    else:
        status = Text(
            f"check exited {result.exit_code}",
            style="bold green" if result.exit_code == 0 else "bold red",
        )
        border = "green" if result.exit_code == 0 else "red"
    lines: list[RenderableType] = [status]
    if result.stdout:
        lines.append(Text(result.stdout.rstrip("\n")))
    if result.stderr:
        lines.append(Text(result.stderr.rstrip("\n"), style="red"))
    if not result.stdout and not result.stderr and not result.timed_out:
        lines.append(Text("(no output)", style="dim"))
    panel(Group(*lines), title="check", border_style=border)


def no_check_command() -> None:
    panel(Text("This item has no check command.", style="dim"), title="check")


def submission(result: SubmissionResult) -> None:
    table = Table(title=None, header_style="bold cyan")
    for column in ("evaluator", "assurance", "outcome", "summary"):
        table.add_column(column)
    for row in result.evidence:
        table.add_row(row.evaluator, row.assurance.value, row.outcome.value, row.summary)
    lines: list[RenderableType] = [table]
    if result.grade is None:
        lines.append(Text("Unjudged, no schedule change.", style="yellow"))
    else:
        lines.append(Text(f"Grade: {result.grade} ({result.outcome.value})", style="bold"))
        if result.card is not None:
            lines.append(Text(f"Next review: {_next_review(result.card)}"))
    if result.skipped:
        lines.append(
            Text(f"warning: not assessed (not UTF-8): {', '.join(result.skipped)}", style="yellow")
        )
    panel(Group(*lines), title="evidence")


def nothing_to_practise(curriculum: Curriculum, progress: Progress) -> None:
    panel(
        Text(
            f"Nothing to practise in {curriculum.title}. Done: {progress.done}/{progress.total}.",
            style="dim",
        ),
        title="done",
    )


def reflection_question(question: ReflectionQuestion, index: int, total: int) -> None:
    prompt = question.id.replace("_", " ").title()
    panel(
        Group(Text(prompt, style="bold"), Text(""), Markdown(question.prompt)),
        title=f"before the review · {index}/{total}",
    )


def agent_unavailable(reason: str) -> None:
    panel(
        Text(f"A2A agent unavailable: {reason}", style="yellow"),
        title="agents",
        border_style="yellow",
    )


def editor_unavailable(workspace: Path, reason: object) -> None:
    panel(
        Group(
            Text(f"No editor opened: {reason}"),
            Text(f"Workspace: {workspace}", style="dim"),
            Text(
                "Set [editor].command in settings.toml, or export DOJO_EDITOR for one shell.",
                style="dim",
            ),
        ),
        title="editor",
        border_style="yellow",
    )


def resumed() -> None:
    panel(Text("Resuming the active session. Already-run checks are kept.", style="dim"))


def abandoned() -> None:
    panel(Text("Nothing recorded.", style="dim"))


def help_commands() -> None:
    hint(COMMANDS)


def discussion_help() -> None:
    hint(DISCUSSION_COMMANDS)


def polish_help() -> None:
    hint(POLISH_COMMANDS)


def _next_review(card: Card) -> str:
    anchor = card.last_review_at or card.created_at
    due = card.due_at.astimezone()
    days = max(0, (card.due_at - anchor).days)
    return f"{due:%Y-%m-%d} (in {days} day{'s' if days != 1 else ''})"

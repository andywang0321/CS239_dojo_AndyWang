"""The practice-session views: statement, check output, submission and commands.

Rich provides layout, not semantics: markup is off, so a title or a path is printed
literally. The statement is Markdown because that is how a curriculum writes it; a check's
stdout and stderr are printed as they are.
"""

from pathlib import Path

lazy from rich.markdown import Markdown
lazy from rich.table import Table

from dojo.app.ports import CommandResult
from dojo.app.submit import SubmissionResult
from dojo.domain.catalog import Curriculum, Item
from dojo.domain.learning import Card
from dojo.domain.progress import Progress
from dojo.ui.console import console


def statement(curriculum: Curriculum, item: Item, text: str, workspace: Path) -> None:
    view = console()
    view.print(f"{curriculum.title} · {item.title}")
    view.print(f"workspace: {workspace}")
    view.print(Markdown(text))
    help_commands()


def check(result: CommandResult) -> None:
    view = console()
    view.print("check timed out" if result.timed_out else f"check exited {result.exit_code}")
    if result.stdout:
        view.print(result.stdout.rstrip("\n"))
    if result.stderr:
        view.print(result.stderr.rstrip("\n"), style="red")
    if not result.stdout and not result.stderr and not result.timed_out:
        view.print("(no output)")


def no_check_command() -> None:
    console().print("This item has no check command.")


def submission(result: SubmissionResult) -> None:
    view = console()
    table = Table(title="Evidence")
    for column in ("evaluator", "assurance", "outcome", "summary"):
        table.add_column(column)
    for row in result.evidence:
        table.add_row(row.evaluator, row.assurance.value, row.outcome.value, row.summary)
    view.print(table)
    if result.grade is None:
        view.print("Unjudged, no schedule change.")
    else:
        view.print(f"Grade: {result.grade} ({result.outcome.value})")
        if result.card is not None:
            view.print(f"Next review: {_next_review(result.card)}")
    if result.skipped:
        view.print(f"warning: not assessed (not UTF-8): {', '.join(result.skipped)}")


def nothing_to_practise(curriculum: Curriculum, progress: Progress) -> None:
    view = console()
    view.print(f"Nothing to practise in {curriculum.title}.")
    view.print(f"Done: {progress.done}/{progress.total}")


def editor_unavailable(workspace: Path, reason: object) -> None:
    view = console()
    view.print(f"No editor opened: {reason}")
    view.print(f"Workspace: {workspace}")
    view.print("Set [editor].command in settings.toml, or export DOJO_EDITOR for one shell.")


def resumed() -> None:
    console().print("Resuming the active session. Already-run checks are kept.")


def abandoned() -> None:
    console().print("Nothing recorded.")


def help_commands() -> None:
    view = console()
    view.print("Commands:")
    view.print("  open       open the workspace in your editor")
    view.print("  check      run the item's check command")
    view.print("  submit     assess the workspace and end the session")
    view.print("  learn      learn the topic with the teacher, then `practice`")
    view.print("  quit       abandon the session; nothing is recorded")
    view.print("  statement  print the statement again")
    view.print("  help       this list")
    view.print("Any other text asks the tutor at your current hint level.")


def _next_review(card: Card) -> str:
    anchor = card.last_review_at or card.created_at
    due = card.due_at.astimezone()
    days = max(0, (card.due_at - anchor).days)
    return f"{due:%Y-%m-%d} (in {days} day{'s' if days != 1 else ''})"

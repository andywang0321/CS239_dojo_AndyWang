"""Deterministic terminal rendering for the summary commands.

Markup is off, so curriculum titles and paths are printed literally. The console is
rebuilt for every view so nothing is cached between commands.
"""

from collections.abc import Sequence
from datetime import datetime

lazy from rich.table import Table

from dojo.domain.catalog import Curriculum
from dojo.domain.learning import CurriculumRecord, SessionRecord
from dojo.domain.progress import Progress
from dojo.ui.console import console


def roadmap(progress: Progress) -> None:
    view = console()
    view.print(f"{progress.curriculum}: {progress.done}/{progress.total} done")
    for topic in progress.topics:
        table = Table(title=topic.topic.title)
        table.add_column("item")
        table.add_column("status")
        for entry in topic.items:
            table.add_row(entry.item.title, entry.status.value)
        view.print(table)


def history(records: Sequence[SessionRecord]) -> None:
    if not records:
        console().print("No sessions yet.")
        return
    table = Table(title="History")
    for column in ("date", "curriculum", "item", "grade", "outcome"):
        table.add_column(column)
    for record in records:
        table.add_row(
            _date(record.submitted_at),
            record.curriculum,
            record.item_title,
            "-" if record.grade is None else str(record.grade),
            "-" if record.outcome is None else record.outcome.value,
        )
    console().print(table)


def curricula(records: Sequence[CurriculumRecord], active: str | None) -> None:
    table = Table(title="Curricula")
    for column in ("active", "id", "title", "version", "items", "path"):
        table.add_column(column)
    for record in records:
        table.add_row(
            "*" if record.id == active else "",
            record.id,
            record.title,
            record.version,
            str(record.item_count),
            str(record.root),
        )
    console().print(table)


def enrolled(curriculum: Curriculum, active: bool) -> None:
    view = console()
    view.print(f"Enrolled {curriculum.title} ({curriculum.id})")
    view.print(f"  version: {curriculum.version}")
    view.print(f"  items: {len(curriculum.items)}")
    view.print(f"  path: {curriculum.root}")
    if active:
        view.print("  active: yes")


def unenrolled(curriculum: str, active: str | None) -> None:
    view = console()
    view.print(f"Unenrolled {curriculum}. Installed files and history are kept.")
    if active is None:
        view.print("No active curriculum. Run `dojo enroll <path-or-url>` to add one.")
    else:
        view.print(f"Active curriculum: {active}.")


def errors(messages: Sequence[str]) -> None:
    view = console()
    for message in messages:
        view.print(f"error: {message}", style="red")


def _date(when: datetime) -> str:
    return when.astimezone().strftime("%Y-%m-%d %H:%M")

"""Deterministic terminal rendering for the seven commands.

Rich provides layout, not semantics: markup is off, so curriculum titles and paths are
printed literally. The console is rebuilt for every view so nothing is cached between
commands, and tests read plain captured text.
"""

from collections.abc import Sequence
from datetime import datetime

lazy from rich.console import Console
lazy from rich.panel import Panel
lazy from rich.table import Table

from dojo.domain.catalog import Curriculum
from dojo.domain.learning import CurriculumRecord, SessionRecord
from dojo.domain.progress import DailyPlan, Progress


def daily(curriculum: Curriculum, plan: DailyPlan, progress: Progress) -> None:
    next_item = plan.next_item.title if plan.next_item is not None else "nothing left to start"
    body = f"Due: {len(plan.due)}    Done: {progress.done}/{progress.total}\nNext: {next_item}"
    _console().print(Panel(body, title=curriculum.title, subtitle=curriculum.id))


def roadmap(progress: Progress) -> None:
    console = _console()
    console.print(f"{progress.curriculum}: {progress.done}/{progress.total} done")
    for topic in progress.topics:
        table = Table(title=topic.topic.title)
        table.add_column("item")
        table.add_column("status")
        for entry in topic.items:
            table.add_row(entry.item.title, entry.status.value)
        console.print(table)


def history(records: Sequence[SessionRecord]) -> None:
    if not records:
        _console().print("No sessions yet.")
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
    _console().print(table)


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
    _console().print(table)


def enrolled(curriculum: Curriculum, active: bool) -> None:
    console = _console()
    console.print(f"Enrolled {curriculum.title} ({curriculum.id})")
    console.print(f"  version: {curriculum.version}")
    console.print(f"  items: {len(curriculum.items)}")
    console.print(f"  path: {curriculum.root}")
    if active:
        console.print("  active: yes")


def unenrolled(curriculum: str, active: str | None) -> None:
    console = _console()
    console.print(f"Unenrolled {curriculum}. Installed files and history are kept.")
    if active is None:
        console.print("No active curriculum. Run `dojo enroll <path-or-url>` to add one.")
    else:
        console.print(f"Active curriculum: {active}.")


def errors(messages: Sequence[str]) -> None:
    console = _console()
    for message in messages:
        console.print(f"error: {message}", style="red")


def _date(when: datetime) -> str:
    return when.strftime("%Y-%m-%d %H:%M")


def _console() -> Console:
    return Console(markup=False, highlight=False, soft_wrap=True)

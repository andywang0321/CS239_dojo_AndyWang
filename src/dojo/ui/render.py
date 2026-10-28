"""Deterministic terminal rendering for the summary commands.

The roadmap is a compact tree: the current topic expands to every item, every other topic
is one collapsed line. All views are rounded panels; markup stays off so titles and paths
print literally.
"""

from collections.abc import Sequence
from datetime import datetime

from rich.console import Group, RenderableType
from rich.text import Text
lazy from rich.table import Table

from dojo.domain.catalog import Curriculum
from dojo.domain.learning import CurriculumRecord, SessionRecord
from dojo.domain.progress import ItemProgress, ItemStatus, Progress, TopicProgress
from dojo.ui.console import panel

_STATUS: dict[ItemStatus, tuple[str, str]] = {
    ItemStatus.DONE: ("✓", "green"),
    ItemStatus.DUE: ("↻", "yellow"),
    ItemStatus.NEXT: ("→", "bold cyan"),
    ItemStatus.OPEN: ("○", "white"),
    ItemStatus.LOCKED: ("·", "dim"),
    ItemStatus.RETIRED: ("-", "dim"),
}


def roadmap(progress: Progress) -> None:
    current = _current_topic(progress)
    lines: list[RenderableType] = []
    for topic in progress.topics:
        if topic is current:
            done = sum(1 for entry in topic.items if entry.status is ItemStatus.DONE)
            lines.append(
                Text(f"{topic.topic.title}  ·  {done}/{len(topic.items)}", style="bold cyan")
            )
            lines.extend(_item_line(entry) for entry in topic.items)
        else:
            state = "complete" if topic.complete else ("locked" if not topic.unlocked else "open")
            lines.append(
                Text(
                    f"{topic.topic.title}  ·  {len(topic.items)} items  ·  {state}",
                    style="dim" if not topic.unlocked else "white",
                )
            )
    panel(
        Group(*lines),
        title=f"{progress.curriculum} · {progress.done}/{progress.total} done",
    )


def history(records: Sequence[SessionRecord]) -> None:
    if not records:
        panel(Text("No sessions yet.", style="dim"), title="history")
        return
    table = Table(title=None, header_style="bold cyan")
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
    panel(table, title="history")


def curricula(records: Sequence[CurriculumRecord], active: str | None) -> None:
    table = Table(title=None, header_style="bold cyan")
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
    panel(table, title="curricula")


def enrolled(curriculum: Curriculum, active: bool) -> None:
    lines = [
        Text(f"Enrolled {curriculum.title} ({curriculum.id})", style="bold green"),
        Text(f"version: {curriculum.version}"),
        Text(f"items: {len(curriculum.items)}"),
        Text(f"path: {curriculum.root}", style="dim"),
    ]
    if active:
        lines.append(Text("active: yes", style="green"))
    panel(Group(*lines), title="enrolled", border_style="green")


def unenrolled(curriculum: str, active: str | None) -> None:
    lines = [Text(f"Unenrolled {curriculum}. Installed files and history are kept.")]
    if active is None:
        lines.append(Text("No active curriculum. Run `dojo enroll <path-or-url>` to add one."))
    else:
        lines.append(Text(f"Active curriculum: {active}."))
    panel(Group(*lines), title="unenrolled", border_style="yellow")


def errors(messages: Sequence[str]) -> None:
    panel(
        Group(*(Text(f"error: {message}", style="red") for message in messages)),
        title="error",
        border_style="red",
    )


def message(text: str, *, title: str | None = None, border_style: str = "yellow") -> None:
    panel(Text(text), title=title, border_style=border_style)


def _current_topic(progress: Progress) -> TopicProgress | None:
    for topic in progress.topics:
        if topic.unlocked and not topic.complete:
            return topic
    return next((topic for topic in progress.topics if not topic.complete), None)


def _item_line(entry: ItemProgress) -> Text:
    symbol, style = _STATUS[entry.status]
    return Text(f"  {symbol} {entry.item.title}  {entry.status.value}", style=style)


def _date(when: datetime) -> str:
    return when.astimezone().strftime("%Y-%m-%d %H:%M")

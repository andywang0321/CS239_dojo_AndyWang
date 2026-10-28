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


def roadmap(progress: Progress, title: str | None = None) -> None:
    current = _current_topic(progress)
    width = max((len(topic.topic.id) for topic in progress.topics), default=0)
    lines: list[RenderableType] = []
    for index, topic in enumerate(progress.topics):
        last = index == len(progress.topics) - 1
        branch = "└── " if last else "├── "
        active = [entry for entry in topic.items if entry.status is not ItemStatus.RETIRED]
        done = sum(1 for entry in active if entry.status in {ItemStatus.DONE, ItemStatus.DUE})
        icon, style, suffix = _topic_state(topic, done, len(active), current, progress)
        lines.append(
            Text.assemble(
                (branch, "dim"),
                (topic.topic.id.ljust(width), style),
                ("  ", ""),
                (icon + " ", style),
                (f"{done}/{len(active)}", style),
                (suffix, "dim"),
            )
        )
        if topic is not current:
            continue
        child_prefix = "    " if last else "│   "
        for position, entry in enumerate(active):
            child_last = position == len(active) - 1
            child_branch = "└── " if child_last else "├── "
            lines.append(_item_line(entry, child_prefix + child_branch))
    next_line = _next_line(progress)
    if next_line is not None:
        lines.extend((Text(""), next_line))
    name = title or progress.curriculum
    panel(Group(*lines), title=f"{name} — your progress · {progress.done}/{progress.total} done")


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


def _topic_state(
    topic: TopicProgress,
    done: int,
    total: int,
    current: TopicProgress | None,
    progress: Progress,
) -> tuple[str, str, str]:
    if topic.complete:
        return "✓", "green", ""
    if topic is current:
        return "→", "bold cyan", "  ← next up"
    if not topic.unlocked:
        prereq = _unfinished_prereq(topic, progress)
        return "🔒", "yellow", f"  (finish {prereq})"
    return "○", "white", ""


def _unfinished_prereq(topic: TopicProgress, progress: Progress) -> str:
    complete = {item.topic.id: item.complete for item in progress.topics}
    return next(
        (prereq for prereq in topic.topic.prereqs if not complete.get(prereq, False)),
        topic.topic.prereqs[0] if topic.topic.prereqs else "the previous pattern",
    )


def _item_line(entry: ItemProgress, prefix: str) -> Text:
    icon, style = _STATUS[entry.status]
    number = f"{entry.item.external_id} " if entry.item.external_id else ""
    return Text.assemble(
        (prefix, "dim"),
        (icon + " ", style),
        (number, "dim"),
        (entry.item.title, style),
    )


def _next_line(progress: Progress) -> Text | None:
    for topic in progress.topics:
        entry = next(
            (item for item in topic.items if item.status is ItemStatus.NEXT),
            None,
        )
        if entry is None:
            continue
        number = f"{entry.item.external_id} " if entry.item.external_id else ""
        return Text.assemble(
            ("Next up: ", "bold"),
            (number + entry.item.title, "bold cyan"),
            (f" ({topic.topic.id}) — run `dojo` to start it.", "dim"),
        )
    return None


def _date(when: datetime) -> str:
    return when.astimezone().strftime("%Y-%m-%d %H:%M")

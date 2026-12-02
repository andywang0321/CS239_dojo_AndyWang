"""Small practice-session operations shared by solve, discussion and polish."""

from datetime import UTC, datetime
from pathlib import Path

from dojo.adapters.editor import EditorUnavailable
from dojo.app.study import record_check
from dojo.domain.catalog import Curriculum, Item, Topic
from dojo.domain.learning import Session
from dojo.runtime.compose import Context
from dojo.ui import session as view


def item(curriculum: Curriculum, session: Session) -> Item:
    return next(
        entry for entry in curriculum.items if entry.id == session.item and not entry.retired
    )


def statement(item: Item) -> str:
    return item.statement.read_text(encoding="utf-8")


def workspace(session: Session) -> Path:
    if session.workspace is None:
        raise ValueError("a practice session must have a workspace")
    return session.workspace


def topic(curriculum: Curriculum, item: Item) -> Topic:
    return next(entry for entry in curriculum.topics if entry.id == item.topic)


def polish_statement(context: Context, curriculum: Curriculum, session: Session) -> None:
    current = item(curriculum, session)
    view.statement(curriculum, current, statement(current), view.POLISH_COMMANDS)


def show_statement(context: Context, curriculum: Curriculum, session: Session) -> None:
    current = item(curriculum, session)
    view.statement(curriculum, current, statement(current), view.DISCUSSION_COMMANDS)


def open_editor(context: Context, workspace: Path) -> None:
    solution = workspace / "solution.py"
    target = solution if solution.is_file() else workspace
    try:
        context.editor.open(target)
    except EditorUnavailable as exc:
        view.editor_unavailable(workspace, exc)


def check(context: Context, session: Session, item: Item) -> Session:
    checked, result = record_check(session, item, context.workspace, context.repo)
    if result is None:
        view.no_check_command()
    else:
        view.check(result)
    return checked


def snapshot(context: Context, session: Session, reason: str) -> None:
    if session.workspace is None:
        return
    files = context.workspace.snapshot(session.workspace).files
    context.repo.save_snapshot(session.id, session.mode, reason, files, datetime.now(UTC))

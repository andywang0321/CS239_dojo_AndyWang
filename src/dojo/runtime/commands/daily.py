"""Bare ``dojo``: start or resume the active curriculum's practice session.

The command is the session loop: it shows the task, opens the editor once and then reads
in-session commands until the student submits, quits or the input closes. A crash leaves
the session active so the next `dojo` resumes it.
"""

from datetime import UTC, datetime
from pathlib import Path

from dojo.adapters.editor import EditorUnavailable
from dojo.app.enroll import active_curriculum
from dojo.app.study import StartedSession, abandon, record_check, start_or_resume
from dojo.app.submit import submit
from dojo.domain.catalog import Curriculum, Item
from dojo.domain.learning import Session
from dojo.domain.progress import build_progress
from dojo.runtime.compose import Context
from dojo.ui import session as view

NO_CURRICULUM = "No curriculum enrolled. Run `dojo enroll <path-or-url>` to get started."


def run(context: Context) -> int:
    curriculum = _active(context)
    if curriculum is None:
        print(NO_CURRICULUM)
        return 0
    now = datetime.now(UTC)
    started = start_or_resume(context.repo, context.workspace, curriculum, now)
    if started is None:
        cards = context.repo.cards(curriculum.id)
        view.nothing_to_practise(curriculum, build_progress(curriculum, cards, now))
        return 0
    return _session(context, curriculum, started)


def _session(context: Context, curriculum: Curriculum, started: StartedSession) -> int:
    session = started.session
    item = started.item
    workspace = session.workspace
    if workspace is None:
        raise ValueError("a started session must have a workspace")
    statement = item.statement.read_text(encoding="utf-8")
    view.statement(curriculum, item, statement, workspace)
    if not started.created:
        view.resumed()
    _open(context, workspace)
    while True:
        try:
            command = input("dojo> ").strip().lower()
        except EOFError:
            _abandon(context, session)
            view.abandoned()
            return 0
        except KeyboardInterrupt:
            _abandon(context, session)
            raise
        match command:
            case "open":
                _open(context, workspace)
            case "check":
                session = _check(context, session, item)
            case "submit":
                return _submit(context, curriculum, session, item)
            case "quit":
                _abandon(context, session)
                view.abandoned()
                return 0
            case "statement":
                view.statement(curriculum, item, statement, workspace)
            case "help":
                view.help_commands()
            case "":
                view.help_commands()
            case _:
                view.unknown_command(command)


def _active(context: Context) -> Curriculum | None:
    enrolled = [record for record in context.repo.curricula() if record.enrolled]
    curriculum_id = active_curriculum(enrolled, context.settings)
    return None if curriculum_id is None else context.repo.curriculum(curriculum_id)


def _open(context: Context, workspace: Path) -> None:
    try:
        context.editor.open(workspace)
    except EditorUnavailable as exc:
        view.editor_unavailable(workspace, exc)


def _check(context: Context, session: Session, item: Item) -> Session:
    checked, result = record_check(session, item, context.workspace, context.repo)
    if result is None:
        view.no_check_command()
    else:
        view.check(result)
    return checked


def _submit(context: Context, curriculum: Curriculum, session: Session, item: Item) -> int:
    result = submit(
        session,
        curriculum,
        item,
        context.workspace,
        context.assessor,
        context.repo,
        datetime.now(UTC),
    )
    view.submission(result)
    return 0


def _abandon(context: Context, session: Session) -> None:
    abandon(session, context.repo, datetime.now(UTC))

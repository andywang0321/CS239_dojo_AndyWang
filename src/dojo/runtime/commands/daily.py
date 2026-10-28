"""Bare ``dojo``: the practice loop with the tutor and the learn handoff.

`run` is a small loop so `learn` can abandon a session and `practice` can start a fresh
one. Inside a session, the known commands act as in phase 2; any other non-empty text is
a tutor question. A crash leaves the session active so the next `dojo` resumes it.
"""

from datetime import UTC, datetime
from pathlib import Path

from dojo.adapters.editor import EditorUnavailable
from dojo.app.active import active_curriculum
from dojo.app.reflection import ask_questions
from dojo.app.study import StartedSession, abandon, record_check, start_or_resume
from dojo.app.submit import submit
from dojo.domain.catalog import Curriculum, Item, Topic
from dojo.domain.learning import Session
from dojo.domain.progress import build_progress
from dojo.runtime.commands import learn as learn_command
from dojo.runtime.commands import review as review_command
from dojo.runtime.commands import tutor as tutor_command
from dojo.runtime.compose import Context
from dojo.ui import render
from dojo.ui import session as view
from dojo.ui.console import read

NO_CURRICULUM = "No curriculum enrolled. Run `dojo enroll <path-or-url>` to get started."


def run(context: Context) -> int:
    curriculum = _active(context)
    if curriculum is None:
        render.message(NO_CURRICULUM, title="practice")
        return 0
    problem = context.agent_host.ensure(curriculum)
    if problem is not None:
        view.agent_unavailable(problem)
    while True:
        now = datetime.now(UTC)
        started = start_or_resume(context.repo, context.workspace, curriculum, now)
        if started is None:
            cards = context.repo.cards(curriculum.id)
            view.nothing_to_practise(curriculum, build_progress(curriculum, cards, now))
            return 0
        if not _practice(context, curriculum, started):
            return 0


def _practice(context: Context, curriculum: Curriculum, started: StartedSession) -> bool:
    """One practice session; `True` means learn asked for a fresh practice session."""
    session = started.session
    item = started.item
    workspace = session.workspace
    if workspace is None:
        raise ValueError("a started session must have a workspace")
    statement = item.statement.read_text(encoding="utf-8")
    view.statement(curriculum, item, statement)
    if not started.created:
        view.resumed()
    while True:
        try:
            text = read("dojo> ").strip()
        except EOFError:
            _abandon(context, session)
            view.abandoned()
            return False
        except KeyboardInterrupt:
            _abandon(context, session)
            raise
        match text.lower():
            case "open":
                _open(context, workspace)
            case "check":
                session = _check(context, session, item)
            case "submit":
                _submit(context, curriculum, session, item, statement)
                return False
            case "quit":
                _abandon(context, session)
                view.abandoned()
                return False
            case "statement":
                view.statement(curriculum, item, statement)
            case "help" | "":
                view.help_commands()
            case "learn":
                spec = learn_command.resolve(context, curriculum)
                if spec is None:
                    continue
                topic = _topic(curriculum, item)
                abandoned = _abandon(context, session)
                return learn_command.run(context, curriculum, topic, abandoned, spec)
            case _:
                session = tutor_command.ask(context, curriculum, session, statement, text)


def _active(context: Context) -> Curriculum | None:
    enrolled = [record for record in context.repo.curricula() if record.enrolled]
    curriculum_id = active_curriculum(enrolled, context.settings)
    return None if curriculum_id is None else context.repo.curriculum(curriculum_id)


def _topic(curriculum: Curriculum, item: Item) -> Topic:
    return next(topic for topic in curriculum.topics if topic.id == item.topic)


def _open(context: Context, workspace: Path) -> None:
    solution = workspace / "solution.py"
    target = solution if solution.is_file() else workspace
    try:
        context.editor.open(target)
    except EditorUnavailable as exc:
        view.editor_unavailable(workspace, exc)


def _check(context: Context, session: Session, item: Item) -> Session:
    checked, result = record_check(session, item, context.workspace, context.repo)
    if result is None:
        view.no_check_command()
    else:
        view.check(result)
    return checked


def _submit(
    context: Context, curriculum: Curriculum, session: Session, item: Item, statement: str
) -> None:
    claims = ask_questions(
        curriculum,
        show=view.reflection_question,
        read=lambda: read("dojo> "),
    )
    result = submit(
        session,
        curriculum,
        item,
        context.workspace,
        context.assessor,
        context.repo,
        datetime.now(UTC),
        claims=claims,
    )
    view.submission(result)
    review_command.run(context, curriculum, statement, result)


def _abandon(context: Context, session: Session) -> Session:
    return abandon(session, context.repo, datetime.now(UTC))

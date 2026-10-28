"""Bare ``dojo``: solve, submit, discuss, polish, submit, done.

A session starts in solve mode. `submit` records the attempt and enters the reviewer
discussion; `polish` returns to the editor with the reviewer as the agent; submitting
again returns to the discussion; `done` completes the session. A crash leaves the
session active, and the next `dojo` resumes its mode.
"""

from dataclasses import replace
from datetime import UTC, datetime

from dojo.app.active import active_curriculum
from dojo.app.reflection import ask_questions
from dojo.app.study import StartedSession, abandon, start_or_resume
from dojo.app.submit import submit
from dojo.domain.catalog import Curriculum, Item
from dojo.domain.ids import Phase, SessionMode, Status
from dojo.domain.learning import Session
from dojo.domain.progress import build_progress
from dojo.runtime.commands import discussion as discussion_command
from dojo.runtime.commands import learn as learn_command
from dojo.runtime.commands import practice
from dojo.runtime.commands import review as review_command
from dojo.runtime.commands import tutor as tutor_command
from dojo.runtime.compose import Context
from dojo.ui import agent as agent_view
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
        outcome = _drive(context, curriculum, started)
        if outcome == "practice":
            continue
        return 0


def _drive(context: Context, curriculum: Curriculum, started: StartedSession) -> str | None:
    session = started.session
    if not started.created:
        view.resumed()
    if session.mode is SessionMode.DISCUSSION:
        agent_view.discussion_intro()
    elif session.mode is SessionMode.POLISH:
        agent_view.polishing()
        practice.polish_statement(context, curriculum, session)
    while True:
        match session.mode:
            case SessionMode.SOLVE:
                action, session = _solve_loop(context, curriculum, session)
            case SessionMode.DISCUSSION:
                action, session = _discussion_loop(context, curriculum, session)
            case SessionMode.POLISH:
                action, session = _polish_loop(context, curriculum, session)
            case _:
                raise AssertionError(f"unhandled session mode: {session.mode!r}")
        if action in {"done", "practice"}:
            return None if action == "done" else "practice"
        session = _switch(context, session, SessionMode(action))


def _solve_loop(context: Context, curriculum: Curriculum, session: Session) -> tuple[str, Session]:
    item = practice.item(curriculum, session)
    statement = practice.statement(item)
    workspace = practice.workspace(session)
    view.statement(curriculum, item, statement)
    while True:
        try:
            text = read("dojo> ").strip()
        except EOFError:
            abandon(session, context.repo, datetime.now(UTC))
            view.abandoned()
            return "done", session
        except KeyboardInterrupt:
            abandon(session, context.repo, datetime.now(UTC))
            raise
        match text.lower():
            case "open":
                practice.open_editor(context, workspace)
            case "check":
                session = practice.check(context, session, item)
            case "submit":
                session = _submit(context, curriculum, session, item, statement)
                agent_view.discussion_intro()
                return "discussion", session
            case "quit":
                abandon(session, context.repo, datetime.now(UTC))
                view.abandoned()
                return "done", session
            case "statement":
                view.statement(curriculum, item, statement)
            case "help" | "":
                view.help_commands()
            case "learn":
                spec = learn_command.resolve(context, curriculum)
                if spec is None:
                    continue
                topic = practice.topic(curriculum, item)
                abandoned = abandon(session, context.repo, datetime.now(UTC))
                practice_again = learn_command.run(context, curriculum, topic, abandoned, spec)
                return ("practice" if practice_again else "done"), session
            case _:
                practice.snapshot(context, session, "tutor")
                session = tutor_command.ask(context, curriculum, session, statement, text)


def _discussion_loop(
    context: Context, curriculum: Curriculum, session: Session
) -> tuple[str, Session]:
    while True:
        try:
            text = read("dojo> ").strip()
        except EOFError:
            _finish(context, session)
            return "done", session
        except KeyboardInterrupt:
            raise
        match text.lower():
            case "polish":
                practice.snapshot(context, session, "polish")
                agent_view.polishing()
                practice.polish_statement(context, curriculum, session)
                return "polish", session
            case "done":
                _finish(context, session)
                return "done", session
            case "statement":
                practice.show_statement(context, curriculum, session)
            case "help" | "":
                view.discussion_help()
            case "quit":
                abandon(session, context.repo, datetime.now(UTC))
                view.abandoned()
                return "done", session
            case _:
                discussion_command.ask(context, curriculum, session, text)


def _polish_loop(context: Context, curriculum: Curriculum, session: Session) -> tuple[str, Session]:
    item = practice.item(curriculum, session)
    statement = practice.statement(item)
    workspace = practice.workspace(session)
    while True:
        try:
            text = read("dojo> ").strip()
        except EOFError:
            _finish(context, session)
            return "done", session
        except KeyboardInterrupt:
            raise
        match text.lower():
            case "open":
                practice.open_editor(context, workspace)
            case "check":
                session = practice.check(context, session, item)
            case "submit":
                session = _submit(context, curriculum, session, item, statement)
                agent_view.discussion_intro()
                return "discussion", session
            case "done":
                _finish(context, session)
                return "done", session
            case "statement":
                view.statement(curriculum, item, statement, view.POLISH_COMMANDS)
            case "help" | "":
                view.polish_help()
            case "quit":
                abandon(session, context.repo, datetime.now(UTC))
                view.abandoned()
                return "done", session
            case _:
                practice.snapshot(context, session, "discussion")
                discussion_command.ask(context, curriculum, session, text)


def _submit(
    context: Context, curriculum: Curriculum, session: Session, item: Item, statement: str
) -> Session:
    practice.snapshot(context, session, "submit")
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
    active = replace(
        result.session,
        phase=Phase.POST_SOLVE,
        status=Status.ACTIVE,
        ended_at=None,
        mode=SessionMode.DISCUSSION,
    )
    context.repo.save_session(active)
    return active


def _switch(context: Context, session: Session, mode: SessionMode) -> Session:
    switched = replace(session, mode=mode, status=Status.ACTIVE, ended_at=None)
    context.repo.save_session(switched)
    return switched


def _finish(context: Context, session: Session) -> Session:
    finished = replace(
        session,
        status=Status.COMPLETED,
        phase=Phase.POST_SOLVE,
        ended_at=datetime.now(UTC),
        mode=SessionMode.DISCUSSION,
    )
    context.repo.save_session(finished)
    agent_view.finished()
    return finished


def _active(context: Context) -> Curriculum | None:
    enrolled = [record for record in context.repo.curricula() if record.enrolled]
    curriculum_id = active_curriculum(enrolled, context.settings)
    return None if curriculum_id is None else context.repo.curriculum(curriculum_id)

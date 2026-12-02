"""Start or resume a practice session, record its check, and abandon it.

The application owns the session lifecycle: an active session wins while its item and
workspace still exist; a stale one is abandoned and a task is chosen from the cards and
the catalog. Everything the domain needs is passed in; the clock is a parameter.
"""

import uuid
from dataclasses import dataclass, replace
from datetime import datetime

from dojo.app.ports import CommandResult, Repo, Workspace
from dojo.domain.catalog import Curriculum, Item
from dojo.domain.ids import Phase, SessionMode, Status
from dojo.domain.learning import Session
from dojo.domain.task import TaskChoice, choose_task

CHECK_TIMEOUT_SECONDS = 60.0


@dataclass(frozen=True, slots=True)
class StartedSession:
    session: Session
    item: Item
    created: bool


def start_or_resume(
    repo: Repo, workspace: Workspace, curriculum: Curriculum, now: datetime
) -> StartedSession | None:
    """Resume the curriculum's live session, or start the next warm-up or solve."""
    active = repo.active_session(curriculum.id)
    if active is not None:
        item = _resumable(curriculum, active)
        if item is not None and active.workspace is not None and workspace.exists(active.workspace):
            return StartedSession(session=active, item=item, created=False)
        abandon(active, repo, now)
    choice = choose_task(curriculum, repo.cards(curriculum.id), now)
    if choice is None:
        return None
    session = _start(workspace, curriculum, choice, repo, now)
    return StartedSession(session=session, item=choice.item, created=True)


def record_check(
    session: Session, item: Item, workspace: Workspace, repo: Repo
) -> tuple[Session, CommandResult | None]:
    """Run the item's visible check in the session workspace and store its output."""
    if item.check is None or session.workspace is None:
        return session, None
    result = workspace.run(session.workspace, item.check, CHECK_TIMEOUT_SECONDS)
    checked = replace(session, check_output=_check_output(result))
    repo.save_session(checked)
    return checked, result


def abandon(session: Session, repo: Repo, now: datetime) -> Session:
    """End a session without an attempt; `quit` and a stale workspace both use this."""
    abandoned = replace(session, status=Status.ABANDONED, ended_at=now)
    repo.save_session(abandoned)
    return abandoned


def _resumable(curriculum: Curriculum, session: Session) -> Item | None:
    item = next((item for item in curriculum.items if item.id == session.item), None)
    return None if item is None or item.retired else item


def _start(
    workspace: Workspace,
    curriculum: Curriculum,
    choice: TaskChoice,
    repo: Repo,
    now: datetime,
) -> Session:
    session_id = uuid.uuid4().hex
    root = workspace.create(curriculum, choice.item, session_id)
    session = Session(
        id=session_id,
        curriculum=curriculum.id,
        item=choice.item.id,
        kind=choice.kind,
        phase=Phase.SOLVING,
        started_at=now,
        ended_at=None,
        status=Status.ACTIVE,
        workspace=root,
        mode=SessionMode.SOLVE,
    )
    repo.save_session(session)
    repo.save_snapshot(
        session.id,
        SessionMode.SOLVE,
        "start",
        workspace.snapshot(root).files,
        now,
    )
    return session


def _check_output(result: CommandResult) -> str:
    output = "\n".join(part.rstrip("\n") for part in (result.stdout, result.stderr) if part)
    if not result.timed_out:
        return output
    return f"{output}\ncheck timed out" if output else "check timed out"

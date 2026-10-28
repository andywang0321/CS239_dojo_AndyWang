"""The ports the application layer depends on.

A use case may hold a `Repo`, an `Installer`, a `SettingsStore`, an `Editor`, a
`Workspace`, an `Assessor` or a `ToolProbe`; it never holds a `sqlite3.Connection`, a
`subprocess` or a `git` binary. The composition root in `dojo.runtime.compose` constructs
the concrete implementations.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

from dojo.domain.ai import AiCall
from dojo.domain.catalog import Curriculum, Evaluator, Item
from dojo.domain.ids import AttemptId, CurriculumId, SessionId
from dojo.domain.learning import (
    Attempt,
    Card,
    CurriculumRecord,
    Evidence,
    Review,
    Session,
    SessionRecord,
    SubmissionFile,
    Turn,
)
from dojo.domain.settings import Settings
from dojo.protocol.contracts import AssessmentRequest, AssessmentResult


class Repo(Protocol):
    def save_curriculum(self, curriculum: Curriculum) -> None:
        """Upsert the catalog; mark rows absent from the manifest as not present."""
        ...

    def set_enrolled(self, curriculum_id: CurriculumId, enrolled: bool) -> None: ...

    def curricula(self) -> list[CurriculumRecord]: ...

    def curriculum(self, curriculum_id: CurriculumId) -> Curriculum | None: ...

    def cards(self, curriculum_id: CurriculumId) -> list[Card]: ...

    def save_card(self, card: Card) -> None: ...

    def history(self, limit: int) -> list[SessionRecord]: ...

    def save_session(self, session: Session) -> None: ...

    def active_session(self, curriculum_id: CurriculumId) -> Session | None: ...

    def save_submission(
        self,
        session: Session,
        attempt: Attempt,
        files: Sequence[SubmissionFile],
        evidence: Sequence[Evidence],
        card: Card | None,
    ) -> None:
        """Record the completed session, attempt, files, evidence and card in one write."""
        ...

    def save_turn(self, session_id: SessionId, turn: Turn) -> None: ...

    def turns(self, session_id: SessionId) -> list[Turn]: ...

    def save_ai_call(self, call: AiCall) -> None: ...

    def save_review(self, attempt_id: AttemptId, review: Review) -> None: ...


class Installer(Protocol):
    """Install a curriculum source. The adapter owns the curricula directory.

    `prepare` clones a git source into a temporary directory (or returns a local path);
    `commit` moves or links it into place once the manifest has been validated;
    `discard` removes a prepared install that never became valid.
    """

    def prepare(self, source: str) -> Path: ...

    def commit(self, prepared: Path, curriculum_id: CurriculumId) -> Path: ...

    def discard(self, prepared: Path) -> None: ...


class SettingsStore(Protocol):
    def load(self) -> Settings: ...

    def save(self, settings: Settings) -> None: ...

    def path(self) -> Path: ...


class Editor(Protocol):
    def open(self, path: Path) -> None: ...


@dataclass(frozen=True, slots=True)
class CommandResult:
    exit_code: int
    stdout: str
    stderr: str
    timed_out: bool


@dataclass(frozen=True, slots=True)
class Snapshot:
    files: tuple[SubmissionFile, ...]
    skipped: tuple[str, ...]


class Workspace(Protocol):
    def create(self, curriculum: Curriculum, item: Item, session_id: SessionId) -> Path: ...

    def exists(self, path: Path) -> bool: ...

    def snapshot(self, root: Path) -> Snapshot: ...

    def run(self, root: Path, argv: Sequence[str], timeout: float) -> CommandResult: ...


class Assessor(Protocol):
    def assess(
        self,
        curriculum: Curriculum,
        request: AssessmentRequest,
        evaluators: Sequence[Evaluator],
    ) -> list[AssessmentResult]: ...


class ToolProbe(Protocol):
    def tools(self, curriculum: Curriculum) -> frozenset[str]: ...


class AgentHost(Protocol):
    """Start the local A2A agents a curriculum declares, and stop the ones we started."""

    def ensure(self, curriculum: Curriculum) -> str | None:
        """Start missing agents; return the first problem, or None when all are ready."""
        ...

    def stop(self) -> None: ...

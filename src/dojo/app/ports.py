"""The ports the application layer depends on.

A use case may hold a `Repo`, an `Installer`, a `SettingsStore` or an `Editor`; it never
holds a `sqlite3.Connection`, a `subprocess` or a `git` binary. The composition root in
`dojo.runtime.compose` constructs the concrete implementations.
"""

from pathlib import Path
from typing import Protocol

from dojo.domain.catalog import Curriculum
from dojo.domain.ids import CurriculumId
from dojo.domain.learning import Card, CurriculumRecord, SessionRecord
from dojo.domain.settings import Settings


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

"""Enroll a curriculum, pause an enrollment, and resolve the active one.

Install, validate, commit and re-validate from the installed root, verify the curriculum
server and A2A agent cards, then write the catalog and enrollment. Failures are values.
"""

from collections.abc import Callable, Sequence
from dataclasses import dataclass, replace
from pathlib import Path

from dojo.app.a2a import AgentProbe, verify_capabilities
from dojo.app.ports import Installer, Repo, SettingsStore, ToolProbe
from dojo.domain.catalog import Curriculum
from dojo.domain.ids import CurriculumId
from dojo.domain.learning import CurriculumRecord
from dojo.domain.settings import Settings
from dojo.protocol.errors import ManifestErrors
from dojo.protocol.manifest import load_manifest

type ManifestLoader = Callable[[Path], Curriculum]


class InstallError(Exception):
    """An installer could not prepare or commit a curriculum source."""


@dataclass(frozen=True, slots=True)
class Enrolled:
    curriculum: Curriculum
    active: bool


@dataclass(frozen=True, slots=True)
class EnrollmentFailure:
    errors: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class Unenrolled:
    curriculum: CurriculumId
    active: CurriculumId | None


@dataclass(frozen=True, slots=True)
class UnenrollFailure:
    message: str


type EnrollResult = Enrolled | EnrollmentFailure
type UnenrollResult = Unenrolled | UnenrollFailure


def active_curriculum(
    records: Sequence[CurriculumRecord], settings: Settings
) -> CurriculumId | None:
    """The configured curriculum when it is enrolled, otherwise the first enrolled one."""
    enrolled = [record.id for record in records if record.enrolled]
    if settings.active_curriculum in enrolled:
        return settings.active_curriculum
    return enrolled[0] if enrolled else None


def enroll(
    source: str,
    *,
    repo: Repo,
    installer: Installer,
    settings_store: SettingsStore,
    settings: Settings,
    probe: ToolProbe,
    agent_probe: AgentProbe,
    load: ManifestLoader = load_manifest,
) -> EnrollResult:
    try:
        prepared = installer.prepare(source)
    except InstallError as exc:
        return EnrollmentFailure((str(exc),))
    try:
        prepared_manifest = load(prepared)
        installed = installer.commit(prepared, prepared_manifest.id)
        curriculum = load(installed)
    except (ManifestErrors, InstallError) as exc:
        installer.discard(prepared)
        return EnrollmentFailure(_messages(exc))
    try:
        tools = probe.tools(curriculum) if curriculum.evaluators else frozenset()
    except Exception as exc:  # a broken server is an enrollment failure, not a crash
        return EnrollmentFailure(
            (f"cannot verify the curriculum server's tools: {exc}; not enrolled, files kept",)
        )
    missing = sorted({evaluator.tool for evaluator in curriculum.evaluators} - tools)
    if missing:
        return EnrollmentFailure(
            (
                f"curriculum {curriculum.id!r} is missing evaluator tools: "
                f"{', '.join(missing)}; not enrolled, the installed files are kept",
            )
        )
    problem = verify_capabilities(curriculum, agent_probe)
    if problem is not None:
        return EnrollmentFailure((f"{problem}; not enrolled, the installed files are kept",))
    repo.save_curriculum(curriculum)
    repo.set_enrolled(curriculum.id, True)
    return Enrolled(
        curriculum=curriculum, active=_activate(curriculum, repo, settings_store, settings)
    )


def unenroll(
    curriculum_id: CurriculumId,
    *,
    repo: Repo,
    settings_store: SettingsStore,
    settings: Settings,
) -> UnenrollResult:
    record = next((item for item in repo.curricula() if item.id == curriculum_id), None)
    if record is None:
        return UnenrollFailure(
            f"unknown curriculum {curriculum_id!r}; run `dojo curricula` to see what is installed"
        )
    if not record.enrolled:
        return UnenrollFailure(f"curriculum {curriculum_id!r} is not enrolled")
    repo.set_enrolled(curriculum_id, False)
    active = settings.active_curriculum
    if active == curriculum_id:
        remaining = [item.id for item in repo.curricula() if item.enrolled]
        active = remaining[0] if remaining else None
        settings_store.save(replace(settings, active_curriculum=active))
    return Unenrolled(curriculum=curriculum_id, active=active)


def _activate(
    curriculum: Curriculum,
    repo: Repo,
    settings_store: SettingsStore,
    settings: Settings,
) -> bool:
    enrolled = {record.id for record in repo.curricula() if record.enrolled}
    configured = settings.active_curriculum
    if configured is not None and configured in enrolled:
        return configured == curriculum.id
    settings_store.save(replace(settings, active_curriculum=curriculum.id))
    return True


def _messages(exc: ManifestErrors | InstallError) -> tuple[str, ...]:
    if isinstance(exc, ManifestErrors):
        return tuple(str(error) for error in exc.errors)
    return (str(exc),)

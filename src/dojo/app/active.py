"""Resolve the active curriculum from the catalog and the one settings file."""

from collections.abc import Sequence

from dojo.domain.ids import CurriculumId
from dojo.domain.learning import CurriculumRecord
from dojo.domain.settings import Settings


def active_curriculum(
    records: Sequence[CurriculumRecord], settings: Settings
) -> CurriculumId | None:
    """The configured curriculum when it is enrolled, otherwise the first enrolled one."""
    enrolled = [record.id for record in records if record.enrolled]
    if settings.active_curriculum in enrolled:
        return settings.active_curriculum
    return enrolled[0] if enrolled else None

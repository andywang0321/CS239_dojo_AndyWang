"""``dojo progress [curriculum]``: the roadmap and every item's status."""

from datetime import UTC, datetime

from dojo.app.active import active_curriculum
from dojo.domain.progress import build_progress
from dojo.runtime.compose import Context
from dojo.ui import render

NO_CURRICULUM = "No curriculum enrolled. Run `dojo enroll <path-or-url>` to get started."


def run(context: Context, curriculum_id: str | None) -> int:
    if curriculum_id is None:
        enrolled = [record for record in context.repo.curricula() if record.enrolled]
        curriculum_id = active_curriculum(enrolled, context.settings)
    if curriculum_id is None:
        render.message(NO_CURRICULUM, title="progress")
        return 0
    curriculum = context.repo.curriculum(curriculum_id)
    if curriculum is None:
        render.errors(
            [
                f"Unknown curriculum {curriculum_id!r}. "
                "Run `dojo curricula` to see what is installed."
            ]
        )
        return 1
    cards = context.repo.cards(curriculum.id)
    render.roadmap(build_progress(curriculum, cards, datetime.now(UTC)), curriculum.title)
    return 0

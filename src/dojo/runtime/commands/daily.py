"""Bare ``dojo``: today's plan for the active curriculum."""

from datetime import UTC, datetime

from dojo.app.enroll import active_curriculum
from dojo.domain.progress import build_progress, daily_plan
from dojo.runtime.compose import Context
from dojo.ui import render

NO_CURRICULUM = "No curriculum enrolled. Run `dojo enroll <path-or-url>` to get started."


def run(context: Context) -> int:
    enrolled = [record for record in context.repo.curricula() if record.enrolled]
    curriculum_id = active_curriculum(enrolled, context.settings)
    if curriculum_id is None:
        print(NO_CURRICULUM)
        return 0
    curriculum = context.repo.curriculum(curriculum_id)
    if curriculum is None:
        print(NO_CURRICULUM)
        return 0
    now = datetime.now(UTC)
    cards = context.repo.cards(curriculum.id)
    render.daily(
        curriculum,
        daily_plan(curriculum, cards, now),
        build_progress(curriculum, cards, now),
    )
    return 0

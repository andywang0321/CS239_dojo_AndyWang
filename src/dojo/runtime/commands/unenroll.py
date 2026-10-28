"""``dojo unenroll <curriculum>``: pause an enrollment; files and history stay."""

from dojo.app.enroll import Unenrolled, UnenrollFailure, unenroll
from dojo.runtime.compose import Context
from dojo.ui import render


def run(context: Context, curriculum_id: str) -> int:
    result = unenroll(
        curriculum_id,
        repo=context.repo,
        settings_store=context.settings_store,
        settings=context.settings,
    )
    match result:
        case Unenrolled(curriculum=curriculum, active=active):
            render.unenrolled(curriculum, active)
            return 0
        case UnenrollFailure(message=message):
            render.errors([message])
            return 1
    raise AssertionError(f"unhandled unenrollment result: {result!r}")

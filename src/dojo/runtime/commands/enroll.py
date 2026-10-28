"""``dojo enroll <source>``: install, validate, enroll and activate a curriculum."""

from dojo.app.enroll import Enrolled, EnrollmentFailure, enroll
from dojo.runtime.compose import Context
from dojo.ui import render


def run(context: Context, source: str) -> int:
    result = enroll(
        source,
        repo=context.repo,
        installer=context.installer,
        settings_store=context.settings_store,
        settings=context.settings,
        probe=context.probe,
        agent_probe=context.agent_probe,
        agent_host=context.agent_host,
    )
    match result:
        case Enrolled(curriculum=curriculum, active=active):
            render.enrolled(curriculum, active)
            return 0
        case EnrollmentFailure(errors=errors):
            render.errors(errors)
            return 1
    raise AssertionError(f"unhandled enrollment result: {result!r}")

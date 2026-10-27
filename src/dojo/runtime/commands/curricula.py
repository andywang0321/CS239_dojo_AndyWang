"""``dojo curricula``: the enrolled curricula and which one is active."""

from dojo.app.enroll import active_curriculum
from dojo.runtime.compose import Context
from dojo.ui import render

NONE_ENROLLED = "No curricula enrolled. Run `dojo enroll <path-or-url>` to get started."


def run(context: Context) -> int:
    enrolled = [record for record in context.repo.curricula() if record.enrolled]
    if not enrolled:
        print(NONE_ENROLLED)
        return 0
    render.curricula(enrolled, active_curriculum(enrolled, context.settings))
    return 0

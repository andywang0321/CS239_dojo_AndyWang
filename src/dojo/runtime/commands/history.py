"""``dojo history [--limit N]``: past submitted sessions."""

from dojo.runtime.compose import Context
from dojo.ui import render


def run(context: Context, limit: int) -> int:
    render.history(context.repo.history(limit))
    return 0

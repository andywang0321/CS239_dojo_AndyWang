"""``dojo history [N|all]``: past submitted attempts, newest first."""

from dojo.runtime.compose import Context
from dojo.ui import render


def run(context: Context, spec: str) -> int:
    limit = _limit(spec)
    if limit is None and spec.strip().lower() != "all":
        render.errors(["history expects a positive number of attempts or `all`"])
        return 1
    render.history(context.repo.history(limit))
    return 0


def _limit(spec: str) -> int | None:
    text = spec.strip().lower()
    if text == "all":
        return None
    try:
        value = int(text)
    except ValueError:
        return None
    return value if value > 0 else None

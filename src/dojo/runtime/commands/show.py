"""``dojo show <n>``: one past attempt, its solution, review and conversation."""

from dojo.runtime.compose import Context
from dojo.ui import render


def run(context: Context, ordinal: int) -> int:
    if ordinal < 1:
        render.errors(["attempt numbers start at 1; `1` is the most recent attempt"])
        return 1
    detail = context.repo.attempt_detail_at(ordinal)
    if detail is None:
        render.errors([f"There is no attempt #{ordinal}."])
        return 1
    curriculum = context.repo.curriculum(detail.attempt.curriculum)
    item = (
        None
        if curriculum is None
        else next((entry for entry in curriculum.items if entry.id == detail.attempt.item), None)
    )
    render.attempt(
        detail,
        ordinal,
        context.repo.turns(detail.session.id),
        context.repo.discussion_turns(detail.session.id),
        context.repo.snapshots(detail.session.id),
        item.title if item is not None else None,
    )
    return 0

"""The reviewer discussion view: the post-solve conversation context."""

from collections.abc import Mapping
from dataclasses import dataclass

from dojo.app.ai.render import (
    claims_block,
    evidence_block,
    grade_text,
    other_files_block,
    sections,
    solution_block,
)
from dojo.app.llm import ChatMessage
from dojo.domain.history import DiscussionTurn
from dojo.domain.ids import Grade
from dojo.domain.learning import Evidence, SubmissionFile


@dataclass(frozen=True, slots=True)
class DiscussionView:
    statement: str
    files: tuple[SubmissionFile, ...]
    evidence: tuple[Evidence, ...]
    grade: Grade | None
    claims: Mapping[str, str]
    review: str
    turns: tuple[DiscussionTurn, ...]
    question: str


def discussion_messages(system: str, view: DiscussionView) -> tuple[ChatMessage, ...]:
    """The post-solve conversation: the review, the submitted work and the discussion."""
    context = sections(
        ("Item statement", view.statement),
        ("Submitted solution", solution_block(view.files)),
        ("Other submitted files", other_files_block(view.files)),
        ("Evidence", evidence_block(view.evidence)),
        ("Grade", grade_text(view.grade)),
        ("Claims", claims_block(view.claims)),
        ("Your previous review", view.review),
    )
    return (
        ChatMessage("system", system.strip()),
        ChatMessage("user", context),
        *(_discussion_turn(turn) for turn in view.turns),
        ChatMessage("user", view.question),
    )


def _discussion_turn(turn: DiscussionTurn) -> ChatMessage:
    return ChatMessage("user" if turn.role == "student" else "assistant", turn.content)

"""The typed views each agent may see, and the messages built from them.

A view is the whole truth available to one role: the tutor sees no evidence, the teacher
never sees the item, the auditor sees no reference solution, and the reviewer exists only
after a submission. The builders keep a fixed order (system, one labeled context message,
then the conversation) so a prompt fingerprint is stable.
"""

from collections.abc import Mapping
from dataclasses import dataclass

from dojo.app.ai.render import (
    claims_block,
    evidence_block,
    files_block,
    grade_text,
    other_files_block,
    sections,
    solution_block,
)
from dojo.app.llm import ChatMessage
from dojo.domain.hints import HintLevel
from dojo.domain.ids import Grade
from dojo.domain.learning import Evidence, SubmissionFile, Turn


@dataclass(frozen=True, slots=True)
class TutorView:
    statement: str
    files: tuple[SubmissionFile, ...]
    check_output: str | None
    turns: tuple[Turn, ...]
    question: str
    level: int


@dataclass(frozen=True, slots=True)
class TeacherView:
    curriculum_title: str
    topic_title: str
    topic_summary: str
    learner_summary: str
    turns: tuple[ChatMessage, ...]


@dataclass(frozen=True, slots=True)
class ReviewerView:
    statement: str
    files: tuple[SubmissionFile, ...]
    evidence: tuple[Evidence, ...]
    grade: Grade | None
    claims: Mapping[str, str]


@dataclass(frozen=True, slots=True)
class AuditView:
    candidate: str
    statement: str
    files: tuple[SubmissionFile, ...]
    level_name: str
    level_may: str


def tutor_messages(system: str, view: TutorView, level: HintLevel) -> tuple[ChatMessage, ...]:
    """The tutor sees the problem, the workspace, prior turns and the current question."""
    context = sections(
        ("Item statement", view.statement),
        ("Student's current solution (solution.py)", solution_block(view.files)),
        ("Other workspace files", other_files_block(view.files)),
        ("Last check output", view.check_output or "(none)"),
    )
    return (
        ChatMessage("system", _tutor_system(system, level)),
        ChatMessage("user", context),
        *(_turn(turn) for turn in view.turns),
        ChatMessage("user", view.question),
    )


def teacher_messages(system: str, view: TeacherView) -> tuple[ChatMessage, ...]:
    """The teacher sees the topic, the learner and the conversation; never the item."""
    context = sections(
        ("Curriculum", view.curriculum_title),
        ("Topic", view.topic_title),
        ("Topic summary", view.topic_summary or "(none)"),
        ("Learner summary", view.learner_summary),
    )
    return (ChatMessage("system", system.strip()), ChatMessage("user", context), *view.turns)


def reviewer_messages(system: str, view: ReviewerView) -> tuple[ChatMessage, ...]:
    """The reviewer sees the solved submission and its evidence, never the conversation."""
    context = sections(
        ("Item statement", view.statement),
        ("Submitted files", files_block(view.files)),
        ("Evidence", evidence_block(view.evidence)),
        ("Grade", grade_text(view.grade)),
        ("Claims", claims_block(view.claims)),
    )
    return (ChatMessage("system", system.strip()), ChatMessage("user", context))


def audit_messages(system: str, view: AuditView) -> tuple[ChatMessage, ...]:
    """The auditor sees the candidate and the level; never evidence or a reference."""
    context = sections(
        ("Candidate tutor answer", view.candidate),
        ("Item statement", view.statement),
        ("Current files", files_block(view.files)),
        ("Hint level", f"{view.level_name}\nMay: {view.level_may}"),
    )
    return (ChatMessage("system", system.strip()), ChatMessage("user", context))


def _tutor_system(system: str, level: HintLevel) -> str:
    rule = (
        f"Current hint level: {level.name}\n"
        f"You may: {level.may}\n"
        "Stay within this level; never reveal what a later level would allow.\n"
        "The student's current solution.py is included above: read it before answering "
        "and refer to the actual code. Never claim you cannot see it."
    )
    return f"{system.strip()}\n\n{rule}"


def _turn(turn: Turn) -> ChatMessage:
    return ChatMessage("user" if turn.role == "student" else "assistant", turn.content)

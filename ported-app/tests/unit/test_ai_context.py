"""The typed views and the messages built from them: what each role may and may not see."""

from collections.abc import Callable

import pytest

from dojo.app.ai.context import (
    AuditView,
    ReviewerView,
    TeacherView,
    TutorView,
    audit_messages,
    reviewer_messages,
    teacher_messages,
    tutor_messages,
)
from dojo.app.llm import ChatMessage
from dojo.domain.hints import HintLevel
from dojo.domain.ids import Assurance, Outcome
from dojo.domain.learning import Evidence
from unit.ai_doubles import (
    CHECK_OUTPUT,
    EVIDENCE_SENTINEL,
    FILES,
    ITEM_ID_SENTINEL,
    NOW,
    STATEMENT,
    TURNS,
)

LEVEL = HintLevel(name="conceptual nudge", may="Name one invariant.")

TUTOR = TutorView(
    statement=STATEMENT,
    files=FILES,
    check_output=CHECK_OUTPUT,
    turns=TURNS,
    question="Why does a set help here?",
    level=1,
)
EVIDENCE = (
    Evidence(
        evaluator="tests",
        assurance=Assurance.MACHINE,
        outcome=Outcome.PASS,
        score=1.0,
        summary=EVIDENCE_SENTINEL,
        details={"checks": 3},
        produced_at=NOW,
    ),
)
REVIEWER = ReviewerView(
    statement=STATEMENT,
    files=FILES,
    evidence=EVIDENCE,
    grade=3,
    claims={"edge cases": "considered"},
)
AUDIT = AuditView(
    candidate="Would a set remove duplicates?",
    statement=STATEMENT,
    files=FILES,
    level_name=LEVEL.name,
    level_may=LEVEL.may,
)
TEACHER = TeacherView(
    curriculum_title="Example",
    topic_title="Hash tables",
    topic_summary="Key to value lookup.",
    learner_summary="New to collections; comfortable with loops.",
    turns=(
        ChatMessage("user", "What is a hash table?"),
        ChatMessage("assistant", "A map from keys to values."),
    ),
)


def test_the_tutor_messages_have_a_fixed_order_and_only_prior_turns() -> None:
    messages = tutor_messages("A tutor prompt.", TUTOR, LEVEL)

    assert messages[0].role == "system"
    assert "A tutor prompt." in messages[0].content
    assert "Current hint level: conceptual nudge" in messages[0].content
    assert "You may: Name one invariant." in messages[0].content
    assert messages[1].role == "user"
    assert STATEMENT in messages[1].content
    assert "Student's current solution (solution.py)" in messages[1].content
    assert "solution.py" in messages[1].content
    assert "Never claim you cannot see it" in messages[0].content
    assert "return word" in messages[1].content
    assert CHECK_OUTPUT in messages[1].content
    assert [message.role for message in messages[2:4]] == ["user", "assistant"]
    assert messages[2].content == "I tried word.upper()."
    assert messages[3].content == "What did that attempt return?"
    assert messages[-1] == ChatMessage("user", TUTOR.question)
    assert sum(message.content == TUTOR.question for message in messages) == 1


def test_the_tutor_context_labels_absent_check_output() -> None:
    view = TutorView(
        statement=STATEMENT,
        files=(),
        check_output=None,
        turns=(),
        question="Any hint?",
        level=0,
    )

    messages = tutor_messages("A tutor prompt.", view, LEVEL)

    assert "Student's current solution (solution.py):\n(none)" in messages[1].content
    assert "Other workspace files:\n(none)" in messages[1].content
    assert "Last check output:\n(none)" in messages[1].content


def test_no_tutor_or_audit_view_can_carry_evidence() -> None:
    assert "evidence" not in TutorView.__dataclass_fields__
    assert "evidence" not in AuditView.__dataclass_fields__


def test_the_audit_context_has_the_candidate_level_and_files_but_no_evidence() -> None:
    messages = audit_messages("An auditor prompt.", AUDIT)

    context = messages[1].content
    assert AUDIT.candidate in context
    assert STATEMENT in context
    assert "solution.py" in context
    assert LEVEL.name in context
    assert LEVEL.may in context
    assert EVIDENCE_SENTINEL not in context
    assert "turns" not in AuditView.__dataclass_fields__


def test_the_teacher_context_has_no_item_statement_id_or_files() -> None:
    messages = teacher_messages("A teacher prompt.", TEACHER)

    context = messages[1].content
    assert "Example" in context
    assert "Hash tables" in context
    assert "Key to value lookup." in context
    assert "comfortable with loops" in context
    assert STATEMENT not in context
    assert ITEM_ID_SENTINEL not in context
    assert "solution.py" not in context
    assert messages[2:] == TEACHER.turns
    fields = set(TeacherView.__dataclass_fields__)
    assert not fields & {"statement", "item", "item_id", "files", "evidence"}


def test_the_reviewer_context_is_the_post_solve_material_only() -> None:
    messages = reviewer_messages("A reviewer prompt.", REVIEWER)

    context = messages[1].content
    assert STATEMENT in context
    assert "solution.py" in context
    assert EVIDENCE_SENTINEL in context
    assert "score 1.00" in context
    assert "3/4" in context
    assert "edge cases: considered" in context
    assert len(messages) == 2
    assert "turns" not in ReviewerView.__dataclass_fields__


def _padded_tutor() -> tuple[ChatMessage, ...]:
    return tutor_messages("  padded  ", TUTOR, LEVEL)


def _padded_audit() -> tuple[ChatMessage, ...]:
    return audit_messages("  padded  ", AUDIT)


def _padded_teacher() -> tuple[ChatMessage, ...]:
    return teacher_messages("  padded  ", TEACHER)


def _padded_reviewer() -> tuple[ChatMessage, ...]:
    return reviewer_messages("  padded  ", REVIEWER)


@pytest.mark.parametrize("build", [_padded_tutor, _padded_audit, _padded_teacher, _padded_reviewer])
def test_every_builder_trims_the_system_prompt(
    build: Callable[[], tuple[ChatMessage, ...]],
) -> None:
    messages = build()

    assert messages[0].role == "system"
    assert messages[0].content.startswith("padded")

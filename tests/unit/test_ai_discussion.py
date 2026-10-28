"""The post-solve discussion: reviewer context, no audit and no hint ladder."""

from datetime import UTC, datetime
from pathlib import Path

from dojo.app.ai.discussion import DEFAULT_DISCUSSION_PROMPT, discuss, resolve_discussion_spec
from dojo.app.ai.discussion_context import DiscussionView, discussion_messages
from dojo.domain.catalog import Curriculum, Display
from dojo.domain.history import DiscussionTurn
from dojo.domain.ids import Assurance, Outcome
from dojo.domain.learning import Evidence
from dojo.domain.settings import DEFAULT_SETTINGS
from unit.ai_doubles import FILES, STATEMENT, ScriptedChat, chat_reply

NOW = datetime(2026, 10, 28, 9, 0, tzinfo=UTC)
REVIEW = '{"summary":"A clear solution.","strengths":["readable"],"improvements":[]}'
EVIDENCE = (
    Evidence(
        evaluator="tests",
        assurance=Assurance.MACHINE,
        outcome=Outcome.PASS,
        score=1.0,
        summary="5/5 cases",
        details={},
        produced_at=NOW,
    ),
)
VIEW = DiscussionView(
    statement=STATEMENT,
    files=FILES,
    evidence=EVIDENCE,
    grade=3,
    claims={"time_complexity": "O(n)", "space_complexity": "O(n)"},
    review=REVIEW,
    turns=(
        DiscussionTurn("student", "Why a set?", NOW),
        DiscussionTurn("reviewer", "Membership.", NOW),
    ),
    question="What about space?",
)


def test_the_reviewer_context_has_the_review_solution_claims_and_conversation() -> None:
    messages = discussion_messages("A discussion prompt.", VIEW)

    context = messages[1].content
    assert STATEMENT in context
    assert "return word" in context
    assert "5/5 cases" in context
    assert "O(n)" in context
    assert "A clear solution." in context
    assert "Why a set?" in messages[2].content
    assert "Membership." in messages[3].content
    assert messages[-1].content == "What about space?"
    assert "Current hint level" not in messages[0].content


def test_the_default_discussion_spec_has_no_hint_policy(tmp_path: Path) -> None:
    curriculum = Curriculum(
        id="example",
        title="Example",
        version="0.1.0",
        source="local",
        license="CC0-1.0",
        root=tmp_path,
        manifest_hash="0" * 64,
        topics=(),
        items=(),
        evaluators=(),
        display=Display(topic="Module", item="Exercise", outline="Path"),
        server=None,
        capabilities={},
        contracts=(),
    )

    spec = resolve_discussion_spec(curriculum, DEFAULT_SETTINGS)

    assert spec.system == DEFAULT_DISCUSSION_PROMPT
    assert spec.purpose == "reviewer"
    assert spec.hint_policy is None


def test_discussion_returns_the_reply_without_an_audit() -> None:
    chat = ScriptedChat(chat_reply("The set is what makes membership O(1)."))

    outcome = discuss(resolve_discussion_spec(_empty(), DEFAULT_SETTINGS), VIEW, chat)

    assert outcome.error is None
    assert outcome.text == "The set is what makes membership O(1)."
    assert len(chat.requests) == 1
    assert chat.requests[0].purpose == "reviewer"
    assert chat.requests[0].json is False
    assert "VERDICT" not in chat.requests[0].messages[0].content


def _empty() -> Curriculum:
    path = Path(".")
    return Curriculum(
        id="example",
        title="Example",
        version="0.1.0",
        source="local",
        license="CC0-1.0",
        root=path,
        manifest_hash="0" * 64,
        topics=(),
        items=(),
        evaluators=(),
        display=Display(topic="Module", item="Exercise", outline="Path"),
        server=None,
        capabilities={},
        contracts=(),
    )

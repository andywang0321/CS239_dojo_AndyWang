"""The terminal views: rounded panels, one-line hints and the compact roadmap."""

from dataclasses import replace
from pathlib import Path

from dojo.domain.catalog import Curriculum, Display, Item, ReflectionQuestion, Topic
from dojo.domain.progress import ItemProgress, ItemStatus, Progress, TopicProgress
from dojo.protocol.contracts import ReviewResult
from dojo.ui import render, review, session


def _item(item_id: str, title: str, topic: str, position: int) -> Item:
    return Item(
        id=item_id,
        topic=topic,
        title=title,
        difficulty=None,
        position=position,
        external_id=None,
        retired=False,
        statement=Path("statement.md"),
        workspace=Path("workspace"),
        check=None,
        evaluators=(),
        claims=(),
    )


def _curriculum() -> Curriculum:
    return Curriculum(
        id="example",
        title="Example",
        version="0.1.0",
        source="local",
        license="CC0-1.0",
        root=Path("/curriculum"),
        manifest_hash="0" * 64,
        topics=(
            Topic(id="basics", title="Basics", summary="", prereqs=(), position=0),
            Topic(id="more", title="More", summary="", prereqs=("basics",), position=1),
        ),
        items=(),
        evaluators=(),
        display=Display(topic="Module", item="Exercise", outline="Path"),
        server=None,
        capabilities={},
        contracts=(),
    )


def _progress() -> Progress:
    basics = Topic(id="basics", title="Basics", summary="", prereqs=(), position=0)
    more = Topic(id="more", title="More", summary="", prereqs=("basics",), position=1)
    shout = _item("shout", "Shout", "basics", 0)
    dedupe = _item("dedupe", "Dedupe", "more", 0)
    return Progress(
        curriculum="example",
        topics=(
            TopicProgress(
                topic=basics,
                items=(
                    ItemProgress(item=shout, status=ItemStatus.NEXT),
                    ItemProgress(item=_item("sum", "Sum", "basics", 1), status=ItemStatus.OPEN),
                ),
                complete=False,
                unlocked=True,
            ),
            TopicProgress(
                topic=more,
                items=(ItemProgress(item=dedupe, status=ItemStatus.LOCKED),),
                complete=False,
                unlocked=False,
            ),
        ),
        done=0,
        total=3,
    )


def test_the_roadmap_expands_only_the_current_topic(capsys) -> None:
    render.roadmap(_progress())

    output = capsys.readouterr().out
    assert "basics" in output
    assert "Shout" in output
    assert "Sum" in output
    assert "more" in output
    assert "🔒" in output
    assert "finish basics" in output
    assert "Next up: Shout (basics)" in output
    assert "Dedupe" not in output
    assert "╭" in output


def test_the_review_is_markdown_in_a_panel(capsys) -> None:
    review.review(
        ReviewResult(
            summary="A clear solution.",
            strengths=("readable",),
            improvements=("name the helper",),
            next_steps=("try a set",),
            quality=0.75,
        )
    )

    output = capsys.readouterr().out
    assert "Summary." in output
    assert "A clear solution." in output
    assert "• readable" in output
    assert "• name the helper" in output
    assert "Quality." in output
    assert "╭" in output


def test_the_statement_is_a_panel_with_one_hint_line(capsys, tmp_path: Path) -> None:
    curriculum = _curriculum()
    item = _item("shout", "Shout", "basics", 0)
    statement = tmp_path / "statement.md"
    statement.write_text("# Shout\n\nReturn the text in upper case.\n", encoding="utf-8")
    item = replace(item, statement=statement)

    session.statement(curriculum, item, statement.read_text())

    output = capsys.readouterr().out
    assert "Example · Shout" in output
    assert "Return the text in upper case." in output
    assert output.count("open · check · submit · learn · quit · statement · help") == 1
    assert "╭" in output


def test_the_tutor_answer_is_a_markdown_panel(capsys) -> None:
    from dojo.ui import agent

    agent.answer("**Read** the code first.\n\n- one\n- two", 0, "articulate the blockage")

    output = capsys.readouterr().out
    assert "tutor · level 0 (articulate the blockage)" in output
    assert "Read the code first." in output
    assert "• one" in output
    assert "╭" in output


def test_the_prompt_is_styled_and_read_from_stdin(monkeypatch, capsys) -> None:
    from dojo.ui import console

    monkeypatch.setattr("builtins.input", lambda: "check")
    assert console.read("dojo> ") == "check"
    assert "dojo>" in capsys.readouterr().out


def test_a_reflection_question_is_a_panel(capsys) -> None:
    session.reflection_question(
        ReflectionQuestion(id="time_complexity", prompt="What is the Big-O time?"),
        1,
        2,
    )

    output = capsys.readouterr().out
    assert "before the review · 1/2" in output
    assert "Time Complexity" in output
    assert "What is the Big-O time?" in output
    assert "╭" in output

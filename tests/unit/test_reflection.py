"""Post-solve reflection: declared questions, ordered answers and EOF."""

from pathlib import Path

from dojo.app.reflection import ask_questions
from dojo.domain.catalog import Curriculum, Display, ReflectionQuestion


def _curriculum(*questions: ReflectionQuestion) -> Curriculum:
    return Curriculum(
        id="example",
        title="Example",
        version="0.1.0",
        source="local",
        license="CC0-1.0",
        root=Path("/curriculum"),
        manifest_hash="0" * 64,
        topics=(),
        items=(),
        evaluators=(),
        display=Display(topic="Module", item="Exercise", outline="Path"),
        server=None,
        capabilities={},
        contracts=(),
        reflection=questions,
    )


def test_no_questions_asks_nothing() -> None:
    shown: list[str] = []
    read = lambda: "unused"  # noqa: E731

    answers = ask_questions(_curriculum(), show=lambda q, i, n: shown.append(q.id), read=read)

    assert answers == {}
    assert shown == []


def test_questions_are_shown_in_order_and_answers_are_claimed_by_id() -> None:
    curriculum = _curriculum(
        ReflectionQuestion(id="time_complexity", prompt="Time?"),
        ReflectionQuestion(id="space_complexity", prompt="Space?"),
    )
    shown: list[tuple[str, int, int]] = []
    values = iter(["O(n)", " O(1) "])

    answers = ask_questions(
        curriculum,
        show=lambda q, i, n: shown.append((q.id, i, n)),
        read=lambda: next(values),
    )

    assert shown == [("time_complexity", 1, 2), ("space_complexity", 2, 2)]
    assert answers == {"time_complexity": "O(n)", "space_complexity": "O(1)"}


def test_an_eof_keeps_the_answers_collected_so_far() -> None:
    curriculum = _curriculum(
        ReflectionQuestion(id="time_complexity", prompt="Time?"),
        ReflectionQuestion(id="space_complexity", prompt="Space?"),
    )
    values = iter(["O(n)"])

    def read() -> str:
        try:
            return next(values)
        except StopIteration:
            raise EOFError from None

    answers = ask_questions(curriculum, show=lambda *_: None, read=read)

    assert answers == {"time_complexity": "O(n)"}

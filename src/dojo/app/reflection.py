"""Post-solve reflection: the engine asks the curriculum's questions, the student answers.

The answers are claims, not evidence. They travel with the attempt to the assessors and
the reviewer, which may point out a mismatch; they never change the grade. A curriculum
with no questions is asked nothing.
"""

from collections.abc import Callable, Mapping

from dojo.domain.catalog import Curriculum, ReflectionQuestion

type ShowQuestion = Callable[[ReflectionQuestion, int, int], None]
type ReadAnswer = Callable[[], str]


def ask_questions(
    curriculum: Curriculum, *, show: ShowQuestion, read: ReadAnswer
) -> Mapping[str, str]:
    """Ask each declared question once; an EOF keeps the answers collected so far."""
    answers: dict[str, str] = {}
    total = len(curriculum.reflection)
    for index, question in enumerate(curriculum.reflection, 1):
        show(question, index, total)
        try:
            answers[question.id] = read().strip()
        except EOFError:
            break
    return answers

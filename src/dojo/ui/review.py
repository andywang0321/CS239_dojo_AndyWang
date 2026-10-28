"""The post-solve review view: advice after the grade, never a second verdict."""

from dojo.protocol.contracts import ReviewResult
from dojo.ui.console import console


def review(result: ReviewResult) -> None:
    view = console()
    view.print("review · advisory, the grade stands", style="dim")
    view.print(f"Summary: {result.summary}")
    _bullets("Strengths", result.strengths)
    _bullets("Improvements", result.improvements)
    _bullets("Next steps", result.next_steps)
    if result.quality is not None:
        view.print(f"Quality: {result.quality:.2f}/1")


def unavailable(reason: str) -> None:
    view = console()
    view.print(f"review unavailable: {reason}", style="yellow")


def _bullets(label: str, items: tuple[str, ...]) -> None:
    if not items:
        return
    view = console()
    view.print(f"{label}:")
    for item in items:
        view.print(f"  - {item}")

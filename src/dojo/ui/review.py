"""The post-solve review view: Markdown advice after the grade, never a second verdict."""

lazy from rich.markdown import Markdown

from dojo.protocol.contracts import ReviewResult
from dojo.ui.console import panel


def review(result: ReviewResult) -> None:
    panel(
        Markdown(_markdown(result)),
        title="review · advisory, the grade stands",
        border_style="magenta",
    )


def unavailable(reason: str) -> None:
    panel(f"review unavailable: {reason}", title="review", border_style="yellow")


def _markdown(result: ReviewResult) -> str:
    lines = [f"**Summary.** {result.summary}", ""]
    for label, items in (
        ("Strengths", result.strengths),
        ("Improvements", result.improvements),
        ("Next steps", result.next_steps),
    ):
        if items:
            lines.append(f"### {label}")
            lines.extend(f"- {item}" for item in items)
            lines.append("")
    if result.quality is not None:
        lines.append(f"**Quality.** {result.quality:.2f} / 1")
    return "\n".join(lines)

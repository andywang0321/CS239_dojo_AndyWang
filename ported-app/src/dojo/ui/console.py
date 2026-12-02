"""One shared console: rounded panels, a coloured prompt and dim hints.

Markup stays off so curriculum titles, paths and evaluator output are printed literally.
Styling is applied with `Text` and Rich renderables, never by parsing user text.
"""

from rich import box
from rich.console import Console, RenderableType
from rich.panel import Panel
from rich.text import Text

PANEL_BORDER = "cyan"


def console() -> Console:
    return Console(markup=False, highlight=False)


def panel(
    renderable: RenderableType,
    *,
    title: str | None = None,
    border_style: str = PANEL_BORDER,
) -> None:
    console().print(
        Panel(
            renderable,
            title=title,
            box=box.ROUNDED,
            border_style=border_style,
            padding=(0, 1),
        )
    )


def hint(text: str) -> None:
    """One line of virtual command text, never a list."""
    console().print(Text(text, style="dim"))


def prompt(text: str) -> None:
    """Print a styled prompt; the caller reads the line with `input()`."""
    console().print(Text(text, style="bold bright_cyan"), end="")


def read(text: str) -> str:
    """Print a styled prompt and read one line."""
    prompt(text)
    return input()

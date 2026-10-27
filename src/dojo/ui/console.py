"""One plain-text console per view.

Markup is off, so curriculum titles, paths and evaluator output are printed literally.
Nothing is cached between commands; tests read the captured plain text.
"""

lazy from rich.console import Console


def console() -> Console:
    return Console(markup=False, highlight=False, soft_wrap=True)

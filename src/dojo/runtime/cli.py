"""The command-line boundary.

This module parses arguments, calls a use case and returns an exit code. It owns no SQL,
no manifest parsing and no domain rules. Phase 1 wires the seven commands through the
composition root; until then this is a runnable stub.
"""

import argparse
from collections.abc import Sequence

from dojo import __version__

COMMANDS = ("progress", "history", "curricula", "enroll", "unenroll", "settings")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="dojo",
        description="Spaced repetition and personalized multi-agent tutoring.",
    )
    parser.add_argument("--version", action="version", version=f"dojo {__version__}")
    subparsers = parser.add_subparsers(dest="command", metavar="COMMAND")
    subparsers.add_parser("progress", help="roadmap and progress").add_argument(
        "curriculum", nargs="?"
    )
    subparsers.add_parser("history", help="past sessions").add_argument(
        "--limit", type=int, default=20
    )
    subparsers.add_parser("curricula", help="enrolled curricula")
    subparsers.add_parser("enroll", help="install and enroll a curriculum").add_argument(
        "source"
    )
    subparsers.add_parser("unenroll", help="pause an enrollment").add_argument(
        "curriculum"
    )
    subparsers.add_parser("settings", help="open the config file in your editor")
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    print(f"dojo {__version__}: {args.command or 'daily'} is not wired up yet (phase 1)")
    return 0

"""The command-line boundary.

This module parses arguments, dispatches to a use case and returns an exit code. It owns
no SQL, no manifest parsing and no domain rules. A context it builds is closed on the way
out; an injected context belongs to the caller.
"""

import argparse
from collections.abc import Sequence

from dojo import __version__
from dojo.adapters.toml_settings import SettingsFileError
from dojo.runtime.commands import curricula, daily, enroll, history, progress, settings, unenroll
from dojo.runtime.compose import Context, build_context

COMMANDS = ("progress", "history", "curricula", "enroll", "unenroll", "settings")

HELP_EPILOG = (
    "Run `dojo` with no command to start or resume today's practice session: that is the "
    "daily entrypoint. The six subcommands above are the rest of the surface."
)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="dojo",
        description="Spaced repetition and personalized multi-agent tutoring.",
        epilog=HELP_EPILOG,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument("--version", action="version", version=f"dojo {__version__}")
    subcommands = parser.add_subparsers(dest="command", metavar="COMMAND")

    progress_parser = subcommands.add_parser("progress", help="roadmap and progress")
    progress_parser.add_argument("curriculum", nargs="?", metavar="CURRICULUM")
    subcommands.add_parser("history", help="past sessions").add_argument(
        "--limit", type=int, default=20, metavar="N"
    )
    subcommands.add_parser("curricula", help="enrolled curricula")
    subcommands.add_parser("enroll", help="install and enroll a curriculum").add_argument(
        "source", metavar="SOURCE"
    )
    subcommands.add_parser("unenroll", help="pause an enrollment; history stays").add_argument(
        "curriculum", metavar="CURRICULUM"
    )
    subcommands.add_parser("settings", help="open the config file in your editor")
    return parser


def main(argv: Sequence[str] | None = None, context: Context | None = None) -> int:
    args = build_parser().parse_args(argv)
    built = context
    try:
        if built is None:
            built = build_context(tolerate_settings_error=args.command == "settings")
        return _dispatch(args, built)
    except KeyboardInterrupt:
        return 130
    except EOFError:
        print("Input closed.")
        return 1
    except SettingsFileError as exc:
        print(f"error: {exc}")
        return 1
    finally:
        if context is None and built is not None:
            built.close()


def _dispatch(args: argparse.Namespace, context: Context) -> int:
    match args.command:
        case None:
            return daily.run(context)
        case "progress":
            return progress.run(context, args.curriculum)
        case "history":
            return history.run(context, args.limit)
        case "curricula":
            return curricula.run(context)
        case "enroll":
            return enroll.run(context, args.source)
        case "unenroll":
            return unenroll.run(context, args.curriculum)
        case "settings":
            return settings.run(context)
    raise AssertionError(f"unhandled command: {args.command!r}")

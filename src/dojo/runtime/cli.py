"""The command-line boundary.

This module parses arguments, dispatches to a use case and returns an exit code. It owns
no SQL, no manifest parsing and no domain rules. The first run is special: before a
context is built, an interactive setup may write the config and the shell rc and then
exit, so the user's next command runs in a shell that has ``DOJO_API_KEY``. A context it
builds is closed on the way out; an injected context belongs to the caller.
"""

import argparse
import os
from collections.abc import Sequence

from dojo import __version__
from dojo.adapters.llm.providers import API_KEY_ENV
from dojo.adapters.toml_settings import SettingsFileError
from dojo.runtime import setup
from dojo.runtime.commands import (
    curricula,
    daily,
    enroll,
    history,
    progress,
    settings,
    show,
    unenroll,
)
from dojo.runtime.compose import Context, build_context
from dojo.runtime.config import Paths, paths_from_env

COMMANDS = ("progress", "history", "show", "curricula", "enroll", "unenroll", "settings")

HELP_EPILOG = (
    "Run `dojo` with no command to start or resume today's practice session: that is the "
    "daily entrypoint. The seven subcommands above are the rest of the surface."
)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="dojo",
        description="Spaced repetition and personalized multi-agent tutoring.",
        epilog=HELP_EPILOG,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument("--version", action="version", version=f"dojo {__version__}")
    _add_no_setup(parser)
    subcommands = parser.add_subparsers(dest="command", metavar="COMMAND")

    progress_parser = subcommands.add_parser("progress", help="roadmap and progress")
    progress_parser.add_argument("curriculum", nargs="?", metavar="CURRICULUM")
    history_parser = subcommands.add_parser("history", help="past attempts")
    history_parser.add_argument("limit", nargs="?", default="5", metavar="N|all")
    show_parser = subcommands.add_parser("show", help="show one past attempt")
    show_parser.add_argument("attempt", type=int, metavar="N")
    curricula_parser = subcommands.add_parser("curricula", help="enrolled curricula")
    enroll_parser = subcommands.add_parser("enroll", help="install and enroll a curriculum")
    enroll_parser.add_argument("source", metavar="SOURCE")
    unenroll_parser = subcommands.add_parser("unenroll", help="pause an enrollment; history stays")
    unenroll_parser.add_argument("curriculum", metavar="CURRICULUM")
    settings_parser = subcommands.add_parser("settings", help="open the config file in your editor")
    for command_parser in (
        progress_parser,
        history_parser,
        show_parser,
        curricula_parser,
        enroll_parser,
        unenroll_parser,
        settings_parser,
    ):
        _add_no_setup(command_parser, default=argparse.SUPPRESS)
    return parser


def _add_no_setup(parser: argparse.ArgumentParser, *, default: object = False) -> None:
    parser.add_argument(
        "--no-setup",
        action="store_true",
        default=default,
        help="skip the interactive first-run setup and use the current config",
    )


def main(
    argv: Sequence[str] | None = None,
    context: Context | None = None,
    *,
    setup_session: setup.SetupSession | None = None,
) -> int:
    args = build_parser().parse_args(argv)
    built = context
    try:
        if built is None:
            setup_code = _setup_if_needed(args, setup_session)
            if setup_code is not None:
                return setup_code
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


def _setup_if_needed(args: argparse.Namespace, session: setup.SetupSession | None) -> int | None:
    """Return an exit code when setup ran or was required, otherwise `None`."""
    paths = paths_from_env()
    kind = setup.needs_setup(paths, os.environ)
    if kind == "none":
        return None
    if args.no_setup or _no_setup_env():
        return _setup_skipped(kind, paths)
    if session is None:
        session = setup.SetupSession(io=setup.ConsoleSetupIO(), is_tty=setup.stdin_is_tty())
    if not session.is_tty:
        return _setup_skipped(kind, paths)
    return setup.run_setup(paths, os.environ, session)


def _no_setup_env() -> bool:
    value = os.environ.get("DOJO_NO_SETUP", "").strip().lower()
    return value not in {"", "0", "false", "no", "off"}


def _setup_skipped(kind: setup.SetupKind, paths: Paths) -> int:
    settings_path = paths.config_dir / "settings.toml"
    if kind == "full":
        print(f"dojo setup is not complete: no settings file at {settings_path}.")
        print("Run `dojo` in an interactive terminal to finish setup.")
    else:
        print(f"{API_KEY_ENV} is not set.")
        print("Run `dojo` in an interactive terminal to finish setup, or export")
        print(f'{API_KEY_ENV}. Set [llm] provider = "mock" in {settings_path} to run offline.')
    return 1


def _dispatch(args: argparse.Namespace, context: Context) -> int:
    match args.command:
        case None:
            return daily.run(context)
        case "progress":
            return progress.run(context, args.curriculum)
        case "history":
            return history.run(context, args.limit)
        case "show":
            return show.run(context, args.attempt)
        case "curricula":
            return curricula.run(context)
        case "enroll":
            return enroll.run(context, args.source)
        case "unenroll":
            return unenroll.run(context, args.curriculum)
        case "settings":
            return settings.run(context)
    raise AssertionError(f"unhandled command: {args.command!r}")

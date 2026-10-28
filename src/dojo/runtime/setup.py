"""The first-run wizard: one provider, one key, one settings file.

Setup runs before the composition root, so it can write ``settings.toml`` and the shell
rc without opening the database. It is interactive by design; an injected `SetupSession`
lets tests script the answers and the key check. A malformed settings file is not setup's
business: it falls through to `dojo settings`, the existing repair path.
"""

import getpass
import sys
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Literal, Protocol

from dojo.adapters.llm import build_chat
from dojo.adapters.llm.providers import (
    API_KEY_ENV,
    MOCK_DEFAULT_MODEL,
    MOCK_PROVIDER,
    PROVIDERS,
    default_model_for,
)
from dojo.adapters.toml_settings import SettingsFileError, TomlSettingsStore
from dojo.app.llm import ChatError, ChatMessage, ChatRequest
from dojo.domain.settings import Settings
from dojo.runtime.config import Paths
from dojo.runtime.shell_rc import Shell, ShellRcError, detect_shell, install_key

type SetupKind = Literal["none", "full", "key"]
type KeyValidator = Callable[[Settings, str], str | None]

DEFAULT_PROVIDER = "deepseek"
PROVIDER_CHOICES = (*PROVIDERS, MOCK_PROVIDER)
VALIDATION_MESSAGES = (ChatMessage(role="user", content="Reply with the single word ok."),)


class SetupIO(Protocol):
    def say(self, message: str) -> None: ...

    def prompt(self, message: str, default: str = "") -> str: ...

    def secret(self, message: str) -> str: ...


class ConsoleSetupIO:
    """The real terminal: visible prompts, a hidden key and plain summary lines."""

    def say(self, message: str) -> None:
        print(message)

    def prompt(self, message: str, default: str = "") -> str:
        suffix = f" [{default}]" if default else ""
        answer = input(f"{message}{suffix}: ").strip()
        return answer or default

    def secret(self, message: str) -> str:
        return getpass.getpass(f"{message}: ").strip()


def needs_setup(paths: Paths, env: Mapping[str, str]) -> SetupKind:
    """`full` for a missing or empty config, `key` for a live provider without a key."""
    path = paths.config_dir / "settings.toml"
    if not path.exists():
        return "full"
    try:
        if not path.read_text(encoding="utf-8").strip():
            return "full"
    except OSError, UnicodeDecodeError:
        return "none"
    try:
        settings = TomlSettingsStore(path).load()
    except SettingsFileError:
        return "none"
    provider = settings.provider.strip().lower()
    if provider == MOCK_PROVIDER or provider not in PROVIDERS:
        return "none"
    return "key" if not api_key(env) else "none"


def api_key(env: Mapping[str, str]) -> str:
    return env.get(API_KEY_ENV, "").strip()


def validate_key(settings: Settings, key: str) -> str | None:
    """Send one tiny request to the selected provider's real model; return an error text."""
    request = ChatRequest(
        purpose="tutor",
        model=settings.model,
        messages=VALIDATION_MESSAGES,
        temperature=0.0,
        max_tokens=8,
        timeout=20.0,
    )
    try:
        build_chat(settings, env={API_KEY_ENV: key}).complete(request)
    except ChatError as exc:
        return str(exc)
    return None


@dataclass(frozen=True, slots=True)
class SetupSession:
    io: SetupIO
    is_tty: bool
    validate: KeyValidator = validate_key


def run_setup(
    paths: Paths,
    env: Mapping[str, str],
    session: SetupSession,
    *,
    home: Path | None = None,
) -> int:
    """Run the required setup step; 0 is complete, 1 is aborted or failed."""
    kind = needs_setup(paths, env)
    if kind == "none":
        return 0
    shell = detect_shell(env.get("SHELL"), Path.home() if home is None else home)
    path = paths.config_dir / "settings.toml"
    if kind == "full":
        return _first_run(path, session, shell)
    return _key_only(path, session, shell)


def _first_run(path: Path, session: SetupSession, shell: Shell) -> int:
    io = session.io
    io.say("Welcome to dojo. This sets up the model gateway and your editor.")
    io.say("Press Enter to accept the value in brackets.")
    provider = _ask_provider(io)
    base_url = _ask_base_url(io)
    model = _ask_model(io, provider)
    editor = _ask_editor(io)
    settings = Settings(editor=editor, provider=provider, model=model, base_url=base_url)
    key: str | None = None
    if provider != MOCK_PROVIDER:
        key = _ask_key(io, settings, session.validate)
        if key is None:
            return 1
    try:
        TomlSettingsStore(path).save(settings)
    except (OSError, SettingsFileError) as exc:
        io.say(f"Setup failed: cannot write {path}: {exc}")
        return 1
    return _finish(io, shell, path, settings, key, settings_written=True)


def _key_only(path: Path, session: SetupSession, shell: Shell) -> int:
    io = session.io
    io.say("The settings file exists, but its provider needs an API key.")
    try:
        settings = TomlSettingsStore(path).load()
    except SettingsFileError as exc:
        io.say(f"Setup failed: {exc}")
        return 1
    key = _ask_key(io, settings, session.validate)
    if key is None:
        return 1
    return _finish(io, shell, path, settings, key, settings_written=False)


def _finish(
    io: SetupIO,
    shell: Shell,
    path: Path,
    settings: Settings,
    key: str | None,
    *,
    settings_written: bool,
) -> int:
    backup: Path | None = None
    if key is not None:
        try:
            backup = install_key(shell.rc_path, key, shell.name)
        except (OSError, ShellRcError) as exc:
            io.say(f"Setup failed: cannot update {shell.rc_path}: {exc}")
            if settings_written:
                io.say(f"{path} was written, but the key was not exported.")
            else:
                io.say("Your settings file was not changed.")
            io.say("Fix the problem and run `dojo` again to finish setup.")
            return 1
    _summary(io, path, shell, settings, key, backup, settings_written)
    return 0


def _summary(
    io: SetupIO,
    path: Path,
    shell: Shell,
    settings: Settings,
    key: str | None,
    backup: Path | None,
    settings_written: bool,
) -> None:
    editor = settings.editor or "not set; export DOJO_EDITOR or run `dojo settings`"
    io.say("")
    io.say("Setup complete.")
    io.say(f"  settings: {path}" + ("" if settings_written else " (unchanged)"))
    io.say(f"  editor:   {editor}")
    io.say(f"  provider: {settings.provider} (model {settings.model})")
    if key is not None:
        suffix = f" (backup: {backup})" if backup is not None else ""
        io.say(f"  shell:    {shell.rc_path}{suffix}")
    else:
        io.say("  shell:    unchanged (the mock provider needs no key)")
    io.say("")
    io.say("setup complete; close this terminal and open a new one")


def _ask_provider(io: SetupIO) -> str:
    choices = "/".join(PROVIDER_CHOICES)
    while True:
        answer = io.prompt(f"Provider ({choices})", DEFAULT_PROVIDER).strip().lower()
        if answer in PROVIDER_CHOICES:
            return answer
        io.say(f"Choose one of: {choices}")


def _ask_base_url(io: SetupIO) -> str | None:
    answer = io.prompt("Base URL (optional; Enter for the provider default)", "").strip()
    return answer or None


def _ask_model(io: SetupIO, provider: str) -> str:
    default = default_model_for(provider) or MOCK_DEFAULT_MODEL
    return io.prompt("Model", default).strip() or default


def _ask_editor(io: SetupIO) -> str | None:
    answer = io.prompt("Editor command (optional, e.g. code --wait)", "").strip()
    return answer or None


def _ask_key(io: SetupIO, settings: Settings, validate: KeyValidator) -> str | None:
    while True:
        key = io.secret(f"API key ({API_KEY_ENV})")
        if not key:
            io.say("An API key is required for this provider.")
            continue
        io.say("Validating the key...")
        error = validate(settings, key)
        if error is None:
            return key
        io.say(f"Key validation failed: {error.replace(key, '[redacted]')}")
        if not _confirm(io, "Try again with a different key?", "n"):
            io.say("Setup aborted; nothing was written.")
            return None


def _confirm(io: SetupIO, question: str, default: str) -> bool:
    answer = io.prompt(question, default).strip().lower() or default
    return answer in {"y", "yes"}


def stdin_is_tty() -> bool:
    try:
        return bool(sys.stdin.isatty())
    except AttributeError, ValueError:
        return False

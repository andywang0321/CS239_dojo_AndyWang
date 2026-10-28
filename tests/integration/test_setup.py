"""The CLI's first-run setup: detection, prompting, exit and the shell rc.

No test reaches the network: the key validator is always a scripted double. The setup IO
is scripted too, so `main` never needs a real terminal.
"""

from dataclasses import dataclass, field, replace
from pathlib import Path

import pytest

from dojo.adapters.toml_settings import TomlSettingsStore
from dojo.domain.settings import DEFAULT_SETTINGS, Settings
from dojo.runtime import setup as setup_runtime
from dojo.runtime.cli import main
from dojo.runtime.compose import build_context
from dojo.runtime.shell_rc import BEGIN, ShellRcError


@dataclass
class ScriptedIO:
    answers: list[str] = field(default_factory=list)
    secrets: list[str] = field(default_factory=list)
    says: list[str] = field(default_factory=list)
    prompts: list[str] = field(default_factory=list)

    def say(self, message: str) -> None:
        self.says.append(message)
        print(message)

    def prompt(self, message: str, default: str = "") -> str:
        self.prompts.append(message)
        answer = self.answers.pop(0) if self.answers else default
        return answer or default

    def secret(self, message: str) -> str:
        self.prompts.append(message)
        return self.secrets.pop(0)


@dataclass
class ScriptedValidator:
    errors: list[str | None] = field(default_factory=lambda: [None])
    calls: list[tuple[Settings, str]] = field(default_factory=list)

    def __call__(self, settings: Settings, key: str) -> str | None:
        self.calls.append((settings, key))
        return self.errors.pop(0) if self.errors else None


@pytest.fixture
def env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> dict[str, str]:
    values = {
        "DOJO_DATA_DIR": str(tmp_path / "data"),
        "DOJO_CONFIG_DIR": str(tmp_path / "config"),
        "DOJO_CURRICULA_DIR": str(tmp_path / "data" / "curricula"),
        "DOJO_DB_PATH": str(tmp_path / "data" / "dojo.db"),
        "HOME": str(tmp_path / "home"),
        "SHELL": "/bin/zsh",
        "DOJO_EDITOR": "",
    }
    for key, value in values.items():
        monkeypatch.setenv(key, value)
    monkeypatch.delenv("DOJO_API_KEY", raising=False)
    monkeypatch.delenv("DOJO_NO_SETUP", raising=False)
    return values


def settings_file(env: dict[str, str]) -> Path:
    return Path(env["DOJO_CONFIG_DIR"]) / "settings.toml"


def zshrc(env: dict[str, str]) -> Path:
    return Path(env["HOME"]) / ".zshrc"


def make_session(
    io: ScriptedIO, validator: ScriptedValidator | None = None, *, tty: bool = True
) -> setup_runtime.SetupSession:
    return setup_runtime.SetupSession(io=io, is_tty=tty, validate=validator or ScriptedValidator())


def save_settings(env: dict[str, str], **values: object) -> None:
    TomlSettingsStore(settings_file(env)).save(replace(DEFAULT_SETTINGS, **values))


def test_first_run_writes_the_config_and_rc_then_exits(env: dict[str, str], capsys) -> None:
    io = ScriptedIO(answers=["", "", "", ""], secrets=["sk-test"])
    validator = ScriptedValidator()

    assert main([], setup_session=make_session(io, validator)) == 0

    settings = TomlSettingsStore(settings_file(env)).load()
    assert settings.provider == "deepseek"
    assert settings.model == "deepseek-chat"
    assert "sk-test" not in settings_file(env).read_text(encoding="utf-8")
    rc_text = zshrc(env).read_text(encoding="utf-8")
    assert BEGIN in rc_text
    assert "export DOJO_API_KEY=sk-test" in rc_text
    assert validator.calls[0][1] == "sk-test"
    output = capsys.readouterr().out
    assert "setup complete; close this terminal and open a new one" in output
    assert "sk-test" not in output
    assert not Path(env["DOJO_DB_PATH"]).exists()
    assert not (Path(env["DOJO_DATA_DIR"]) / "workbench").exists()


def test_mock_setup_needs_no_key_and_does_not_touch_the_rc(env: dict[str, str], capsys) -> None:
    io = ScriptedIO(answers=["mock", "", "", ""])
    validator = ScriptedValidator()

    assert main([], setup_session=make_session(io, validator)) == 0

    assert TomlSettingsStore(settings_file(env)).load().provider == "mock"
    assert validator.calls == []
    assert not zshrc(env).exists()
    assert "mock provider needs no key" in capsys.readouterr().out


def test_setup_does_not_continue_the_command_that_started_it(env: dict[str, str], capsys) -> None:
    io = ScriptedIO(answers=["mock", "", "", ""])

    assert main(["curricula"], setup_session=make_session(io)) == 0

    output = capsys.readouterr().out
    assert "No curricula enrolled" not in output
    assert "setup complete; close this terminal and open a new one" in output
    assert not Path(env["DOJO_DB_PATH"]).exists()


def test_key_failure_can_retry_then_succeeds(env: dict[str, str], capsys) -> None:
    io = ScriptedIO(answers=["", "", "", "", "y"], secrets=["sk-bad", "sk-good"])
    validator = ScriptedValidator(errors=["bad key", None])

    assert main([], setup_session=make_session(io, validator)) == 0

    output = capsys.readouterr().out
    assert "Key validation failed: bad key" in output
    assert "sk-bad" not in output
    assert "export DOJO_API_KEY=sk-good" in zshrc(env).read_text(encoding="utf-8")


def test_aborting_key_validation_writes_nothing(env: dict[str, str], capsys) -> None:
    io = ScriptedIO(answers=["", "", "", ""], secrets=["sk-bad"])
    validator = ScriptedValidator(errors=["bad key"])

    assert main([], setup_session=make_session(io, validator)) == 1

    assert not settings_file(env).exists()
    assert not zshrc(env).exists()
    assert "Setup aborted; nothing was written." in capsys.readouterr().out


def test_non_tty_missing_config_fails_actionably_without_prompting(
    env: dict[str, str], capsys
) -> None:
    io = ScriptedIO()
    session = make_session(io, tty=False)

    assert main([], setup_session=session) == 1

    output = capsys.readouterr().out
    assert "setup is not complete" in output
    assert "interactive terminal" in output
    assert io.prompts == []
    assert not settings_file(env).exists()


def test_non_tty_config_missing_the_key_fails_actionably(env: dict[str, str], capsys) -> None:
    save_settings(env, provider="deepseek", model="deepseek-chat")
    io = ScriptedIO()

    assert main([], setup_session=make_session(io, tty=False)) == 1

    output = capsys.readouterr().out
    assert "DOJO_API_KEY is not set" in output
    assert "interactive terminal" in output
    assert "mock" in output
    assert io.prompts == []
    assert not zshrc(env).exists()


def test_skipped_setup_with_an_existing_config_missing_the_key_fails(
    env: dict[str, str], capsys
) -> None:
    save_settings(env, provider="anthropic", model="claude-sonnet-4-5")
    io = ScriptedIO()

    assert main(["--no-setup"], setup_session=make_session(io)) == 1

    output = capsys.readouterr().out
    assert "DOJO_API_KEY is not set" in output
    assert io.prompts == []
    assert not zshrc(env).exists()


def test_no_setup_flag_skips_setup_and_fails_when_config_is_missing(
    env: dict[str, str], capsys
) -> None:
    io = ScriptedIO()
    session = make_session(io)

    assert main(["--no-setup"], setup_session=session) == 1

    output = capsys.readouterr().out
    assert "setup is not complete" in output
    assert io.prompts == []
    assert not settings_file(env).exists()


def test_dojo_no_setup_env_skips_setup_and_fails_when_config_is_missing(
    env: dict[str, str], monkeypatch: pytest.MonkeyPatch, capsys
) -> None:
    monkeypatch.setenv("DOJO_NO_SETUP", "1")
    io = ScriptedIO()

    assert main([], setup_session=make_session(io)) == 1

    assert "setup is not complete" in capsys.readouterr().out
    assert io.prompts == []
    assert not settings_file(env).exists()


def test_no_setup_with_a_config_runs_the_command(env: dict[str, str], capsys) -> None:
    save_settings(env, provider="mock", model="mock")

    assert main(["--no-setup", "curricula"], setup_session=make_session(ScriptedIO())) == 0

    assert "No curricula enrolled" in capsys.readouterr().out

    assert main(["curricula", "--no-setup"], setup_session=make_session(ScriptedIO())) == 0

    assert "No curricula enrolled" in capsys.readouterr().out


def test_help_and_version_never_setup(env: dict[str, str]) -> None:
    with pytest.raises(SystemExit) as help_exit:
        main(["--help"])
    assert help_exit.value.code == 0
    with pytest.raises(SystemExit) as version_exit:
        main(["--version"])
    assert version_exit.value.code == 0
    assert not settings_file(env).exists()


def test_an_injected_context_skips_setup(env: dict[str, str], capsys) -> None:
    context = build_context()
    try:
        assert main(["history"], context=context) == 0
    finally:
        context.close()

    assert "No sessions yet." in capsys.readouterr().out
    assert not settings_file(env).exists()


def test_an_existing_config_without_a_key_asks_only_for_the_key(
    env: dict[str, str], capsys
) -> None:
    save_settings(
        env,
        provider="deepseek",
        model="deepseek-chat",
        editor="vim",
        base_url="http://localhost:8080/v1",
        curricula={"neetcode-150": {"reviewer": {"model": "tiny"}}},
    )
    before = settings_file(env).read_bytes()
    io = ScriptedIO(secrets=["sk-test"])

    assert main([], setup_session=make_session(io)) == 0

    assert settings_file(env).read_bytes() == before
    assert io.prompts == ["API key (DOJO_API_KEY)"]
    assert "export DOJO_API_KEY=sk-test" in zshrc(env).read_text(encoding="utf-8")
    output = capsys.readouterr().out
    assert "(unchanged)" in output
    assert "sk-test" not in output


def test_an_existing_config_with_a_key_never_prompts(
    env: dict[str, str], monkeypatch: pytest.MonkeyPatch, capsys
) -> None:
    save_settings(env, provider="deepseek", model="deepseek-chat")
    monkeypatch.setenv("DOJO_API_KEY", "sk-existing")
    io = ScriptedIO()

    assert main(["history"], setup_session=make_session(io)) == 0

    assert "No sessions yet." in capsys.readouterr().out
    assert io.prompts == []
    assert not zshrc(env).exists()


def test_a_failed_rc_write_is_reported_as_incomplete(
    env: dict[str, str], monkeypatch: pytest.MonkeyPatch, capsys
) -> None:
    io = ScriptedIO(answers=["", "", "", ""], secrets=["sk-test"])

    def fail(*_args: object) -> None:
        raise ShellRcError("read only")

    monkeypatch.setattr(setup_runtime, "install_key", fail)

    assert main([], setup_session=make_session(io)) == 1

    output = capsys.readouterr().out
    assert "Setup failed" in output
    assert "setup complete" not in output
    assert settings_file(env).exists()

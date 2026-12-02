"""First-run setup: detection, prompts, key validation, shell rc and atomic settings."""

from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Any

import pytest

from dojo.adapters.llm.providers import API_KEY_ENV
from dojo.adapters.toml_settings import TomlSettingsStore
from dojo.app.llm import ChatError, ChatReply, ChatRequest
from dojo.domain.settings import DEFAULT_SETTINGS, Settings
from dojo.runtime import setup
from dojo.runtime.config import Paths, paths_from_env
from dojo.runtime.shell_rc import BEGIN, END, ShellRcError, detect_shell, install_key


@dataclass
class ScriptedIO:
    answers: list[str] = field(default_factory=list)
    secrets: list[str] = field(default_factory=list)
    says: list[str] = field(default_factory=list)
    prompts: list[tuple[str, str]] = field(default_factory=list)

    def say(self, message: str) -> None:
        self.says.append(message)

    def prompt(self, message: str, default: str = "") -> str:
        self.prompts.append((message, default))
        answer = self.answers.pop(0) if self.answers else default
        return answer or default

    def secret(self, message: str) -> str:
        self.prompts.append((message, ""))
        return self.secrets.pop(0)


@dataclass
class ScriptedValidator:
    errors: list[str | None] = field(default_factory=lambda: [None])
    calls: list[tuple[Settings, str]] = field(default_factory=list)

    def __call__(self, settings: Settings, key: str) -> str | None:
        self.calls.append((settings, key))
        return self.errors.pop(0) if self.errors else None


def make_paths(tmp_path: Path) -> Paths:
    return paths_from_env(env={"DOJO_CONFIG_DIR": str(tmp_path / "config")}, home=tmp_path / "home")


def make_session(
    io: ScriptedIO, validator: ScriptedValidator | None = None, *, tty: bool = True
) -> setup.SetupSession:
    return setup.SetupSession(io=io, is_tty=tty, validate=validator or ScriptedValidator())


def settings_path(paths: Paths) -> Path:
    return paths.config_dir / "settings.toml"


def save_settings(paths: Paths, **values: object) -> None:
    TomlSettingsStore(settings_path(paths)).save(replace(DEFAULT_SETTINGS, **values))


def test_the_first_run_writes_the_config_the_zshrc_and_a_summary(tmp_path: Path) -> None:
    paths = make_paths(tmp_path)
    io = ScriptedIO(answers=["", "", "", ""], secrets=["sk-test"])
    validator = ScriptedValidator()

    code = setup.run_setup(
        paths, {"SHELL": "/bin/zsh"}, make_session(io, validator), home=tmp_path / "home"
    )

    assert code == 0
    settings = TomlSettingsStore(settings_path(paths)).load()
    assert settings.provider == "deepseek"
    assert settings.model == "deepseek-chat"
    assert settings.editor is None
    assert settings.base_url is None
    text = settings_path(paths).read_text(encoding="utf-8")
    assert "sk-test" not in text
    rc = tmp_path / "home" / ".zshrc"
    rc_text = rc.read_text(encoding="utf-8")
    assert BEGIN in rc_text
    assert END in rc_text
    assert "export DOJO_API_KEY=sk-test" in rc_text
    [call] = validator.calls
    assert call[0].model == "deepseek-chat"
    assert call[1] == "sk-test"
    assert any("setup complete; close this terminal and open a new one" in say for say in io.says)
    assert "sk-test" not in "\n".join(io.says)
    assert all("sk-test" not in prompt for prompt, _ in io.prompts)


@pytest.mark.parametrize(
    ("provider", "model"),
    [
        ("deepseek", "deepseek-chat"),
        ("openai", "gpt-4.1-mini"),
        ("anthropic", "claude-sonnet-4-5"),
        ("mock", "mock"),
    ],
)
def test_the_model_prompt_defaults_to_the_provider_model(
    tmp_path: Path, provider: str, model: str
) -> None:
    paths = make_paths(tmp_path)
    io = ScriptedIO(
        answers=[provider, "", "", ""],
        secrets=[] if provider == "mock" else ["sk-test"],
    )

    code = setup.run_setup(paths, {"SHELL": "/bin/zsh"}, make_session(io), home=tmp_path / "home")

    assert code == 0
    assert TomlSettingsStore(settings_path(paths)).load().model == model
    model_prompt = next((prompt, default) for prompt, default in io.prompts if prompt == "Model")
    assert model_prompt[1] == model


def test_the_base_url_and_editor_are_optional_but_saved_when_given(tmp_path: Path) -> None:
    paths = make_paths(tmp_path)
    io = ScriptedIO(
        answers=["openai", "http://localhost:1234/v1", "", "code --wait"],
        secrets=["sk-test"],
    )

    code = setup.run_setup(paths, {"SHELL": "/bin/zsh"}, make_session(io), home=tmp_path / "home")

    assert code == 0
    settings = TomlSettingsStore(settings_path(paths)).load()
    assert settings.provider == "openai"
    assert settings.base_url == "http://localhost:1234/v1"
    assert settings.editor == "code --wait"


def test_mock_needs_no_key_and_leaves_the_shell_rc_alone(tmp_path: Path) -> None:
    paths = make_paths(tmp_path)
    io = ScriptedIO(answers=["mock", "", "", ""])
    validator = ScriptedValidator()

    code = setup.run_setup(
        paths, {"SHELL": "/bin/zsh"}, make_session(io, validator), home=tmp_path / "home"
    )

    assert code == 0
    assert validator.calls == []
    assert not (tmp_path / "home" / ".zshrc").exists()
    assert "mock" in TomlSettingsStore(settings_path(paths)).load().provider
    assert any("mock provider needs no key" in say for say in io.says)


def test_a_failed_validation_can_retry_and_saves_only_the_good_key(tmp_path: Path) -> None:
    paths = make_paths(tmp_path)
    io = ScriptedIO(answers=["", "", "", "", "y"], secrets=["sk-bad", "sk-good"])
    validator = ScriptedValidator(errors=["the provider said no", None])

    code = setup.run_setup(
        paths, {"SHELL": "/bin/zsh"}, make_session(io, validator), home=tmp_path / "home"
    )

    assert code == 0
    assert [key for _settings, key in validator.calls] == ["sk-bad", "sk-good"]
    assert "Key validation failed: the provider said no" in io.says
    rc_text = (tmp_path / "home" / ".zshrc").read_text(encoding="utf-8")
    assert "sk-good" in rc_text
    assert "sk-bad" not in rc_text
    assert "sk-bad" not in "\n".join(io.says)


def test_aborting_validation_writes_nothing(tmp_path: Path) -> None:
    paths = make_paths(tmp_path)
    io = ScriptedIO(answers=["", "", "", ""], secrets=["sk-bad"])
    validator = ScriptedValidator(errors=["the provider said no"])

    code = setup.run_setup(
        paths, {"SHELL": "/bin/zsh"}, make_session(io, validator), home=tmp_path / "home"
    )

    assert code == 1
    assert not settings_path(paths).exists()
    assert not (tmp_path / "home" / ".zshrc").exists()
    assert "Setup aborted; nothing was written." in io.says


def test_an_existing_config_without_a_key_asks_only_for_the_key(tmp_path: Path) -> None:
    paths = make_paths(tmp_path)
    save_settings(
        paths,
        provider="deepseek",
        model="deepseek-chat",
        editor="vim",
        base_url="http://localhost:8080/v1",
        curricula={"neetcode-150": {"reviewer": {"model": "tiny"}}},
    )
    before = settings_path(paths).read_bytes()
    io = ScriptedIO(secrets=["sk-test"])
    validator = ScriptedValidator()

    code = setup.run_setup(
        paths, {"SHELL": "/bin/zsh"}, make_session(io, validator), home=tmp_path / "home"
    )

    assert code == 0
    assert settings_path(paths).read_bytes() == before
    assert [prompt for prompt, _default in io.prompts] == [f"API key ({API_KEY_ENV})"]
    assert validator.calls[0][0].editor == "vim"
    assert "export DOJO_API_KEY=sk-test" in (tmp_path / "home" / ".zshrc").read_text()
    assert any("(unchanged)" in say for say in io.says)


def test_an_existing_config_with_a_key_needs_no_setup(tmp_path: Path) -> None:
    paths = make_paths(tmp_path)
    save_settings(paths, provider="deepseek", model="deepseek-chat")

    assert setup.needs_setup(paths, {API_KEY_ENV: "sk-test"}) == "none"


def test_a_missing_config_needs_full_setup_even_with_a_key(tmp_path: Path) -> None:
    paths = make_paths(tmp_path)

    assert setup.needs_setup(paths, {API_KEY_ENV: "sk-test"}) == "full"


def test_an_empty_config_needs_full_setup(tmp_path: Path) -> None:
    paths = make_paths(tmp_path)
    settings_path(paths).parent.mkdir(parents=True)
    settings_path(paths).write_text("  \n", encoding="utf-8")

    assert setup.needs_setup(paths, {}) == "full"


def test_a_mock_config_needs_no_setup_even_without_a_key(tmp_path: Path) -> None:
    paths = make_paths(tmp_path)
    save_settings(paths, provider="mock", model="mock")

    assert setup.needs_setup(paths, {}) == "none"


def test_a_live_config_without_a_key_needs_the_key_step(tmp_path: Path) -> None:
    paths = make_paths(tmp_path)
    save_settings(paths, provider="anthropic", model="claude-sonnet-4-5")

    assert setup.needs_setup(paths, {}) == "key"
    assert setup.needs_setup(paths, {API_KEY_ENV: "  "}) == "key"
    assert setup.needs_setup(paths, {API_KEY_ENV: "sk-test"}) == "none"


def test_a_malformed_config_is_left_to_the_settings_command(tmp_path: Path) -> None:
    paths = make_paths(tmp_path)
    settings_path(paths).parent.mkdir(parents=True)
    settings_path(paths).write_text("not toml [[[", encoding="utf-8")

    assert setup.needs_setup(paths, {}) == "none"


def test_a_non_utf8_config_is_left_to_the_settings_command(tmp_path: Path) -> None:
    paths = make_paths(tmp_path)
    settings_path(paths).parent.mkdir(parents=True)
    settings_path(paths).write_bytes(b"\xff\xfe")

    assert setup.needs_setup(paths, {}) == "none"


def test_an_unknown_provider_is_left_to_the_gateway_error(tmp_path: Path) -> None:
    paths = make_paths(tmp_path)
    save_settings(paths, provider="nope")

    assert setup.needs_setup(paths, {}) == "none"


@pytest.mark.parametrize(
    ("shell", "name", "relative"),
    [
        ("/bin/zsh", "zsh", ".zshrc"),
        ("/usr/local/bin/bash", "bash", ".bashrc"),
        ("/opt/homebrew/bin/fish", "fish", ".config/fish/config.fish"),
        (None, "zsh", ".zshrc"),
        ("/bin/sh", "zsh", ".zshrc"),
    ],
)
def test_shell_detection_uses_shell_and_defaults_to_zsh(
    tmp_path: Path, shell: str | None, name: str, relative: str
) -> None:
    detected = detect_shell(shell, tmp_path)

    assert detected.name == name
    assert detected.rc_path == tmp_path / relative


def test_the_rc_block_is_backed_up_and_replaced_idempotently(tmp_path: Path) -> None:
    rc = tmp_path / ".zshrc"
    original = "export FOO=1\nalias ll='ls -l'\n"
    rc.write_text(original, encoding="utf-8")

    backup = install_key(rc, "sk-one", "zsh")
    first = rc.read_text(encoding="utf-8")
    assert backup == tmp_path / ".zshrc.dojo-backup"
    assert backup.read_text(encoding="utf-8") == original
    assert first.count(BEGIN) == 1
    assert first.count(END) == 1
    assert "export FOO=1" in first
    assert "alias ll='ls -l'" in first
    assert "export DOJO_API_KEY=sk-one" in first

    assert install_key(rc, "sk-two", "zsh") == backup
    second = rc.read_text(encoding="utf-8")
    assert second.count(BEGIN) == 1
    assert "sk-two" in second
    assert "sk-one" not in second
    assert backup.read_text(encoding="utf-8") == original


def test_fish_gets_set_gx_and_the_config_directory(tmp_path: Path) -> None:
    rc = tmp_path / ".config" / "fish" / "config.fish"

    install_key(rc, "sk-test", "fish")

    text = rc.read_text(encoding="utf-8")
    assert "set -gx DOJO_API_KEY 'sk-test'" in text
    assert text.count(BEGIN) == 1


def test_bash_gets_an_export_line(tmp_path: Path) -> None:
    rc = tmp_path / ".bashrc"

    install_key(rc, "sk-test", "bash")

    assert "export DOJO_API_KEY=sk-test" in rc.read_text(encoding="utf-8")


def test_a_validation_error_never_echoes_the_key(tmp_path: Path) -> None:
    paths = make_paths(tmp_path)
    io = ScriptedIO(answers=["", "", "", ""], secrets=["sk-secret"])

    def reject(_settings: Settings, key: str) -> str:
        return f"the provider rejected {key}"

    code = setup.run_setup(
        paths,
        {"SHELL": "/bin/zsh"},
        setup.SetupSession(io=io, is_tty=True, validate=reject),
        home=tmp_path / "home",
    )

    assert code == 1
    assert "sk-secret" not in "\n".join(io.says)
    assert "Key validation failed: the provider rejected [redacted]" in io.says


def test_an_existing_dangling_dojo_block_is_replaced_not_duplicated(tmp_path: Path) -> None:
    rc = tmp_path / ".zshrc"
    rc.write_text(f"{BEGIN}\nexport DOJO_API_KEY='old'\n", encoding="utf-8")

    install_key(rc, "sk-new", "zsh")

    text = rc.read_text(encoding="utf-8")
    assert text.count(BEGIN) == 1
    assert "sk-new" in text
    assert "old" not in text


def test_a_failed_shell_rc_write_is_not_a_completed_setup(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    paths = make_paths(tmp_path)
    io = ScriptedIO(answers=["", "", "", ""], secrets=["sk-test"])

    def fail(*_args: object) -> None:
        raise ShellRcError("read only")

    monkeypatch.setattr(setup, "install_key", fail)

    code = setup.run_setup(paths, {"SHELL": "/bin/zsh"}, make_session(io), home=tmp_path / "home")

    assert code == 1
    assert settings_path(paths).exists()
    assert "Setup failed" in "\n".join(io.says)
    assert not any("setup complete" in say for say in io.says)


def test_validate_key_sends_one_tiny_request_with_the_selected_model(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    captured: dict[str, Any] = {}

    class FakeChat:
        def complete(self, request: ChatRequest) -> ChatReply:
            captured["request"] = request
            return ChatReply(text="ok", provider="deepseek", model=request.model, latency_ms=1)

    def fake_build(settings: Settings, env: object = None, transport: object = None) -> FakeChat:
        captured["settings"] = settings
        captured["env"] = env
        return FakeChat()

    monkeypatch.setattr(setup, "build_chat", fake_build)
    settings = Settings(provider="deepseek", model="deepseek-chat")

    assert setup.validate_key(settings, "sk-secret") is None

    assert captured["env"] == {API_KEY_ENV: "sk-secret"}
    request = captured["request"]
    assert request.model == "deepseek-chat"
    assert request.max_tokens <= 16
    assert request.timeout <= 30
    assert "ok" in request.messages[0].content


def test_validate_key_returns_the_gateway_error(monkeypatch: pytest.MonkeyPatch) -> None:
    class FailingChat:
        def complete(self, request: ChatRequest) -> ChatReply:
            raise ChatError("invalid API key")

    monkeypatch.setattr(setup, "build_chat", lambda *_args, **_kwargs: FailingChat())

    error = setup.validate_key(Settings(), "sk-secret")

    assert error == "invalid API key"


def test_settings_save_leaves_no_temporary_file(tmp_path: Path) -> None:
    path = tmp_path / "settings.toml"

    TomlSettingsStore(path).save(DEFAULT_SETTINGS)

    assert path.is_file()
    assert list(tmp_path.glob(".settings.toml.*.tmp")) == []


def test_the_console_io_applies_defaults_and_hides_the_secret(
    monkeypatch: pytest.MonkeyPatch, capsys
) -> None:
    monkeypatch.setattr("builtins.input", lambda _prompt: "")
    prompts: list[str] = []

    def fake_getpass(prompt: str) -> str:
        prompts.append(prompt)
        return " sk-test "

    monkeypatch.setattr(setup.getpass, "getpass", fake_getpass)
    io = setup.ConsoleSetupIO()
    io.say("hello")

    assert io.prompt("Model", "deepseek-chat") == "deepseek-chat"
    assert io.secret("API key (DOJO_API_KEY)") == "sk-test"
    assert prompts == ["API key (DOJO_API_KEY): "]
    assert "hello" in capsys.readouterr().out


def test_stdin_is_tty_is_false_when_stdin_has_no_isatty(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(setup.sys, "stdin", None)

    assert setup.stdin_is_tty() is False


def test_a_failed_settings_replace_keeps_the_previous_file(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    path = tmp_path / "settings.toml"
    store = TomlSettingsStore(path)
    store.save(DEFAULT_SETTINGS)
    before = path.read_text(encoding="utf-8")

    def fail(_source: object, _destination: object) -> None:
        raise OSError("disk full")

    monkeypatch.setattr("dojo.adapters.toml_settings.os.replace", fail)

    with pytest.raises(OSError, match="disk full"):
        store.save(replace(DEFAULT_SETTINGS, editor="vim"))

    assert path.read_text(encoding="utf-8") == before
    assert list(tmp_path.glob(".settings.toml.*.tmp")) == []

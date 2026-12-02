"""End-to-end CLI tests against the example curriculum, offline and in tmp_path."""

import shutil
import subprocess
from collections.abc import Generator
from contextlib import contextmanager
from dataclasses import dataclass, field, replace
from pathlib import Path

import pytest

from dojo.adapters.sqlite import SqliteRepo, connect
from dojo.adapters.toml_settings import TomlSettingsStore
from dojo.app.a2a import A2AReviewOutcome
from dojo.app.llm import ChatError, ChatRequest
from dojo.domain.catalog import Agent, Curriculum
from dojo.domain.settings import DEFAULT_SETTINGS
from dojo.protocol.contracts import ReviewRequest, ReviewResult
from dojo.runtime import cli
from dojo.runtime.cli import main
from dojo.runtime.compose import Context, build_context
from integration.support import compact, plain

REPO_ROOT = Path(__file__).resolve().parents[2]
EXAMPLE = REPO_ROOT / "curriculum-kit" / "example"


@pytest.fixture
def env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> dict[str, str]:
    """A configured environment: the mock provider needs no key and no setup.

    The first-run tests live in `test_setup.py`; these tests exercise the commands after
    setup. A test that needs the missing-config path deletes the seeded file.
    """
    values = {
        "DOJO_DATA_DIR": str(tmp_path / "data"),
        "DOJO_CONFIG_DIR": str(tmp_path / "config"),
        "DOJO_CURRICULA_DIR": str(tmp_path / "data" / "curricula"),
        "DOJO_DB_PATH": str(tmp_path / "data" / "dojo.db"),
        "HOME": str(tmp_path / "home"),
        "DOJO_EDITOR": "",
    }
    for key, value in values.items():
        monkeypatch.setenv(key, value)
    monkeypatch.delenv("DOJO_API_KEY", raising=False)
    monkeypatch.delenv("DOJO_NO_SETUP", raising=False)
    TomlSettingsStore(Path(values["DOJO_CONFIG_DIR"]) / "settings.toml").save(
        replace(DEFAULT_SETTINGS, provider="mock", model="mock")
    )
    return values


def data_dir(env: dict[str, str]) -> Path:
    return Path(env["DOJO_DATA_DIR"])


def config_dir(env: dict[str, str]) -> Path:
    return Path(env["DOJO_CONFIG_DIR"])


def settings_file(env: dict[str, str]) -> Path:
    return config_dir(env) / "settings.toml"


@contextmanager
def open_repo(env: dict[str, str]) -> Generator[SqliteRepo]:
    connection = connect(Path(env["DOJO_DB_PATH"]))
    try:
        yield SqliteRepo(connection)
    finally:
        connection.close()


@dataclass
class RecordingEditor:
    opened: list[Path] = field(default_factory=list)

    def open(self, path: Path) -> None:
        self.opened.append(path)


@dataclass
class FakeA2A:
    """Both A2A ports: enrollment probes the card, a review returns a fixed result."""

    skills_result: frozenset[str] = frozenset({"review"})
    error: Exception | None = None
    calls: list[str] = field(default_factory=list)
    reviews: list[tuple[Agent, str, ReviewRequest]] = field(default_factory=list)

    def skills(self, agent: Agent) -> frozenset[str]:
        self.calls.append(agent.id)
        if self.error is not None:
            raise self.error
        return self.skills_result

    def review(self, agent: Agent, skill: str, request: ReviewRequest) -> A2AReviewOutcome:
        self.reviews.append((agent, skill, request))
        return A2AReviewOutcome(
            result=ReviewResult(summary="A fake A2A review."),
            error=None,
            latency_ms=1,
            prompt_sha256="0" * 64,
            agent=agent.id,
            skill=skill,
        )


class FakeAgentHost:
    def __init__(self) -> None:
        self.ensured: list[str] = []

    def ensure(self, curriculum: Curriculum) -> str | None:
        self.ensured.append(curriculum.id)
        return None

    def stop(self) -> None:
        pass


@dataclass
class FakeProbe:
    """A `ToolProbe` double; enrollment tests must not start the real example server."""

    tools_result: frozenset[str] | None = None
    error: Exception | None = None
    calls: list[str] = field(default_factory=list)
    agents: FakeA2A = field(default_factory=FakeA2A)
    host: FakeAgentHost = field(default_factory=FakeAgentHost)

    def tools(self, curriculum: Curriculum) -> frozenset[str]:
        self.calls.append(curriculum.id)
        if self.error is not None:
            raise self.error
        if self.tools_result is not None:
            return self.tools_result
        return frozenset(evaluator.tool for evaluator in curriculum.evaluators)


@pytest.fixture
def fake_probe(env: dict[str, str], monkeypatch: pytest.MonkeyPatch) -> FakeProbe:
    """Inject fake probes into every context `main` builds; the demo uses the real ones."""
    probe = FakeProbe()
    real_build = build_context

    def build_with_probe(*, tolerate_settings_error: bool = False) -> Context:
        context = real_build(tolerate_settings_error=tolerate_settings_error)
        context.probe = probe
        context.agent_probe = probe.agents
        context.a2a = probe.agents
        context.agent_host = probe.host
        return context

    monkeypatch.setattr(cli, "build_context", build_with_probe)
    return probe


def git(*args: str, cwd: Path) -> None:
    subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True, text=True)


def make_bare_repository(tmp_path: Path, source: Path) -> Path:
    work = tmp_path / "git-work"
    shutil.copytree(source, work)
    git("init", "-q", cwd=work)
    git("add", "-A", cwd=work)
    git(
        "-c",
        "user.name=Test",
        "-c",
        "user.email=test@example.invalid",
        "commit",
        "-q",
        "-m",
        "initial",
        cwd=work,
    )
    bare = tmp_path / "origin.git"
    git("clone", "-q", "--bare", str(work), str(bare), cwd=tmp_path)
    return bare


def test_help_lists_the_subcommands_and_the_daily_entrypoint(capsys) -> None:
    with pytest.raises(SystemExit) as exit_info:
        main(["--help"])

    assert exit_info.value.code == 0
    output = plain(capsys.readouterr().out)
    for command in ("progress", "history", "show", "curricula", "enroll", "unenroll", "settings"):
        assert command in output
    assert "daily entrypoint" in output


def test_version_is_printed(capsys) -> None:
    with pytest.raises(SystemExit) as exit_info:
        main(["--version"])

    assert exit_info.value.code == 0
    assert "dojo 0.1.0" in plain(capsys.readouterr().out)


def test_nothing_enrolled_points_at_dojo_enroll(env: dict[str, str], capsys) -> None:
    assert main([]) == 0
    assert "dojo enroll" in plain(capsys.readouterr().out)

    assert main(["progress"]) == 0
    assert "dojo enroll" in plain(capsys.readouterr().out)

    assert main(["curricula"]) == 0
    assert "No curricula enrolled" in plain(capsys.readouterr().out)

    assert main(["history"]) == 0
    assert "No sessions yet." in plain(capsys.readouterr().out)

    assert main(["history", "20"]) == 0
    assert "No sessions yet." in plain(capsys.readouterr().out)

    assert main(["history", "all"]) == 0
    assert "No sessions yet." in plain(capsys.readouterr().out)

    assert main(["progress", "unknown"]) == 1
    assert "Unknown curriculum" in plain(capsys.readouterr().out)


def test_enroll_then_the_read_commands_then_unenroll(
    env: dict[str, str],
    fake_probe: FakeProbe,
    monkeypatch: pytest.MonkeyPatch,
    capsys,
) -> None:
    assert main(["enroll", str(EXAMPLE)]) == 0
    output = plain(capsys.readouterr().out)
    assert "dojo example" in output
    assert "example" in output
    assert "items: 3" in output
    assert str(EXAMPLE.resolve()) in compact(output)
    assert fake_probe.calls == ["example"]
    assert fake_probe.agents.calls == ["reviewer"]
    assert fake_probe.host.ensured == ["example"]

    link = data_dir(env) / "curricula" / "example"
    assert link.is_symlink()
    assert link.resolve() == EXAMPLE.resolve()
    assert TomlSettingsStore(settings_file(env)).load().active_curriculum == "example"

    assert main(["curricula"]) == 0
    output = plain(capsys.readouterr().out)
    assert "*" in output
    assert "example" in output
    assert "dojo example" in output
    assert "3" in output

    assert main(["progress"]) == 0
    output = plain(capsys.readouterr().out)
    assert "basics" in output
    assert "collections" in output
    assert "Shout" in output
    assert "← next up" in output
    assert "🔒" in output
    assert "0/3 done" in output

    assert main(["progress", "example"]) == 0
    assert "collections" in plain(capsys.readouterr().out)

    monkeypatch.setattr("builtins.input", lambda prompt="": "quit")
    assert main([]) == 0
    output = plain(capsys.readouterr().out)
    assert "dojo example" in output
    assert "Shout" in output
    assert "submit" in output
    assert "Nothing recorded." in output
    sessions = list((data_dir(env) / "workbench" / "example" / "shout").iterdir())
    assert len(sessions) == 1

    assert main(["history"]) == 0
    assert "No sessions yet." in plain(capsys.readouterr().out)

    assert main(["unenroll", "example"]) == 0
    assert "Unenrolled example" in plain(capsys.readouterr().out)
    assert TomlSettingsStore(settings_file(env)).load().active_curriculum is None

    with open_repo(env) as repo:
        records = repo.curricula()
        assert repo.history(20) == []
        assert [(record.id, record.enrolled, record.item_count) for record in records] == [
            ("example", False, 3)
        ]
        assert repo.curriculum("example") is not None

    assert link.exists()
    assert main(["curricula"]) == 0
    assert "No curricula enrolled" in plain(capsys.readouterr().out)
    assert main([]) == 0
    assert "dojo enroll" in plain(capsys.readouterr().out)


def test_unknown_or_already_unenrolled_curriculum_returns_one(
    env: dict[str, str], fake_probe: FakeProbe, capsys
) -> None:
    assert main(["unenroll", "nope"]) == 1
    assert "unknown curriculum" in plain(capsys.readouterr().out)

    assert main(["enroll", str(EXAMPLE)]) == 0
    capsys.readouterr()
    assert main(["unenroll", "example"]) == 0
    assert main(["unenroll", "example"]) == 1
    assert "not enrolled" in plain(capsys.readouterr().out)


def test_an_invalid_manifest_returns_one_and_leaves_no_install(
    env: dict[str, str], capsys, tmp_path: Path
) -> None:
    source = tmp_path / "broken"
    source.mkdir()
    (source / "curriculum.toml").write_text("[dojo]\nformat = 1\n", encoding="utf-8")

    assert main(["enroll", str(source)]) == 1

    output = plain(capsys.readouterr().out)
    assert "error:" in output
    assert "missing required key" in output
    assert list((data_dir(env) / "curricula").iterdir()) == []
    assert (source / "curriculum.toml").is_file()
    with open_repo(env) as repo:
        assert repo.curricula() == []


def test_an_invalid_git_manifest_discards_the_clone(
    env: dict[str, str], capsys, tmp_path: Path
) -> None:
    source = tmp_path / "broken"
    source.mkdir()
    (source / "curriculum.toml").write_text("[dojo]\nformat = 1\n", encoding="utf-8")
    bare = make_bare_repository(tmp_path, source)

    assert main(["enroll", bare.as_uri()]) == 1

    assert "error:" in plain(capsys.readouterr().out)
    assert list((data_dir(env) / "curricula").iterdir()) == []
    assert bare.is_dir()


def test_a_git_enrollment_stores_paths_in_the_installed_root(
    env: dict[str, str], fake_probe: FakeProbe, capsys, tmp_path: Path
) -> None:
    bare = make_bare_repository(tmp_path, EXAMPLE)

    assert main(["enroll", bare.as_uri()]) == 0

    installed = data_dir(env) / "curricula" / "example"
    assert installed.is_dir()
    assert not installed.is_symlink()
    assert (installed / "curriculum.toml").is_file()
    assert str(installed.resolve()) in compact(capsys.readouterr().out)
    assert not [path for path in (data_dir(env) / "curricula").iterdir() if ".tmp-" in path.name]

    with open_repo(env) as repo:
        curriculum = repo.curriculum("example")
        assert curriculum is not None
        assert curriculum.root == installed.resolve()
        assert len(curriculum.items) == 3
        for item in curriculum.items:
            assert item.statement.is_relative_to(installed)
            assert item.statement.is_file()
            assert item.workspace.is_relative_to(installed)
            assert item.workspace.is_dir()


def test_build_context_creates_the_workbench_directory(env: dict[str, str]) -> None:
    context = build_context()
    try:
        assert (data_dir(env) / "workbench").is_dir()
    finally:
        context.close()


def test_build_context_without_a_key_installs_an_unavailable_gateway(
    env: dict[str, str],
) -> None:
    settings_file(env).unlink()

    context = build_context()
    try:
        with pytest.raises(ChatError, match="DOJO_API_KEY is not set"):
            context.chat.complete(ChatRequest(purpose="tutor", model="deepseek-chat", messages=()))
    finally:
        context.close()


def test_build_context_with_an_unknown_provider_still_starts(env: dict[str, str]) -> None:
    TomlSettingsStore(settings_file(env)).save(replace(DEFAULT_SETTINGS, provider="unknown"))

    context = build_context()
    try:
        with pytest.raises(ChatError, match="unknown LLM provider"):
            context.chat.complete(ChatRequest(purpose="tutor", model="deepseek-chat", messages=()))
    finally:
        context.close()


def test_build_context_honours_the_workbench_override(
    env: dict[str, str], monkeypatch: pytest.MonkeyPatch
) -> None:
    workbench = Path(env["DOJO_DATA_DIR"]) / "other-workbench"
    monkeypatch.setenv("DOJO_WORKBENCH_DIR", str(workbench))

    context = build_context()
    try:
        assert workbench.is_dir()
    finally:
        context.close()


def test_enrollment_refuses_a_server_missing_an_evaluator_tool(
    env: dict[str, str], fake_probe: FakeProbe, capsys
) -> None:
    fake_probe.tools_result = frozenset()

    assert main(["enroll", str(EXAMPLE)]) == 1

    output = plain(capsys.readouterr().out)
    assert "error:" in output
    assert "tests.run" in output
    assert "not enrolled" in output
    assert (data_dir(env) / "curricula" / "example").is_symlink()
    with open_repo(env) as repo:
        assert repo.curricula() == []
    assert TomlSettingsStore(settings_file(env)).load().active_curriculum is None


def test_enrollment_reports_a_probe_error_without_enrolling(
    env: dict[str, str], fake_probe: FakeProbe, capsys
) -> None:
    fake_probe.error = RuntimeError("the server did not start")

    assert main(["enroll", str(EXAMPLE)]) == 1

    output = plain(capsys.readouterr().out)
    assert "error:" in output
    assert "the server did not start" in output
    assert "cannot verify" in output
    assert (data_dir(env) / "curricula" / "example").is_symlink()
    with open_repo(env) as repo:
        assert repo.curricula() == []


def test_enrollment_verifies_an_a2a_capability_card(
    env: dict[str, str], fake_probe: FakeProbe, capsys
) -> None:
    assert main(["enroll", str(EXAMPLE)]) == 0

    assert fake_probe.agents.calls == ["reviewer"]
    assert "Enrolled" in plain(capsys.readouterr().out)
    with open_repo(env) as repo:
        curriculum = repo.curriculum("example")
        assert curriculum is not None
        assert curriculum.agents == {"reviewer": Agent(id="reviewer", url="http://127.0.0.1:8765/")}


def test_enrollment_refuses_an_agent_missing_the_skill(
    env: dict[str, str], fake_probe: FakeProbe, capsys
) -> None:
    fake_probe.agents.skills_result = frozenset({"teach"})

    assert main(["enroll", str(EXAMPLE)]) == 1

    output = plain(capsys.readouterr().out)
    assert "error:" in output
    assert "does not expose skill 'review'" in output
    assert "available: teach" in output
    assert "not enrolled" in output
    assert (data_dir(env) / "curricula" / "example").is_symlink()
    with open_repo(env) as repo:
        assert repo.curricula() == []
    assert TomlSettingsStore(settings_file(env)).load().active_curriculum is None


def test_enrollment_reports_an_agent_probe_error_without_enrolling(
    env: dict[str, str], fake_probe: FakeProbe, capsys
) -> None:
    fake_probe.agents.error = RuntimeError("the card did not answer")

    assert main(["enroll", str(EXAMPLE)]) == 1

    output = plain(capsys.readouterr().out)
    assert "error:" in output
    assert "cannot verify A2A agent 'reviewer'" in output
    assert "the card did not answer" in output
    assert (data_dir(env) / "curricula" / "example").is_symlink()
    with open_repo(env) as repo:
        assert repo.curricula() == []


def test_settings_creates_the_file_and_opens_the_editor(env: dict[str, str], capsys) -> None:
    settings_file(env).unlink()
    context: Context = build_context()
    editor = RecordingEditor()
    context.editor = editor
    try:
        assert main(["settings"], context=context) == 0
    finally:
        context.close()

    assert editor.opened == [settings_file(env)]
    assert settings_file(env).is_file()
    assert TomlSettingsStore(settings_file(env)).load() == DEFAULT_SETTINGS
    assert str(settings_file(env)) in compact(capsys.readouterr().out)


def test_settings_without_an_editor_prints_the_path_and_hint(env: dict[str, str], capsys) -> None:
    assert main(["settings"]) == 0

    output = plain(capsys.readouterr().out)
    assert str(settings_file(env)) in compact(output)
    assert "[editor].command" in output
    assert "DOJO_EDITOR" in output
    assert settings_file(env).is_file()


def test_settings_opens_a_malformed_file_with_the_environment_editor(
    env: dict[str, str], monkeypatch: pytest.MonkeyPatch, capsys
) -> None:
    path = settings_file(env)
    path.parent.mkdir(parents=True, exist_ok=True)
    original = b"not toml [[["
    path.write_bytes(original)
    monkeypatch.setenv("DOJO_EDITOR", "true")

    assert main(["settings"]) == 0

    assert str(path) in compact(capsys.readouterr().out)
    assert path.read_bytes() == original


def test_settings_reports_a_malformed_file_without_an_editor(env: dict[str, str], capsys) -> None:
    path = settings_file(env)
    path.parent.mkdir(parents=True, exist_ok=True)
    original = b"not toml [[["
    path.write_bytes(original)

    assert main(["settings"]) == 0

    output = plain(capsys.readouterr().out)
    assert str(path) in compact(output)
    assert "[editor].command" in output
    assert "DOJO_EDITOR" in output
    assert path.read_bytes() == original


def test_a_malformed_settings_file_is_reported(env: dict[str, str], capsys) -> None:
    path = settings_file(env)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("not toml [[[", encoding="utf-8")

    assert main(["curricula"]) == 1

    output = plain(capsys.readouterr().out)
    assert "error:" in output
    assert "invalid TOML" in output


def test_keyboard_interrupt_returns_130(
    env: dict[str, str], monkeypatch: pytest.MonkeyPatch
) -> None:
    def interrupt(*, tolerate_settings_error: bool = False) -> Context:
        raise KeyboardInterrupt

    monkeypatch.setattr(cli, "build_context", interrupt)

    assert main([]) == 130


def test_eof_returns_one(env: dict[str, str], monkeypatch: pytest.MonkeyPatch, capsys) -> None:
    def eof(*, tolerate_settings_error: bool = False) -> Context:
        raise EOFError

    monkeypatch.setattr(cli, "build_context", eof)

    assert main([]) == 1
    assert "Input closed." in plain(capsys.readouterr().out)

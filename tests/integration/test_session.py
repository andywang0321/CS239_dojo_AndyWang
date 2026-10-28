"""The practice session through `main`: start, check, submit, quit and resume.

The context is real except for its assessor and editor: a real temporary SQLite repo, a
real `WorkbenchWorkspace` and a temporary copy of the example curriculum run the commands,
while the fakes keep the MCP server and an interactive editor out of the loop. The copy
selects the LLM reviewer, so no A2A agent is needed and the phase-3 review path stays
offline.
"""

import json
from collections.abc import Callable, Iterator, Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path

import pytest

from dojo.adapters.editor import SystemEditor
from dojo.adapters.sqlite import connect
from dojo.app.llm import Chat, ChatReply, ChatRequest
from dojo.app.ports import Editor
from dojo.domain.catalog import Curriculum, Evaluator
from dojo.domain.ids import Outcome
from dojo.domain.schedule import new_card
from dojo.protocol.contracts import AssessmentRequest, AssessmentResult
from dojo.runtime.cli import main
from dojo.runtime.compose import Context, build_context
from integration.support import copy_example, plain

CORRECT_SHOUT = "def shout(text: str) -> str:\n    return text.upper()\n"
PASS = AssessmentResult(outcome="pass", score=1.0, summary="5/5 cases", details={})
FAIL = AssessmentResult(outcome="fail", score=0.0, summary="0/5 cases", details={})


@pytest.fixture
def env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> dict[str, str]:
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
    return values


class FakeProbe:
    def tools(self, curriculum: Curriculum) -> frozenset[str]:
        return frozenset(evaluator.tool for evaluator in curriculum.evaluators)


@dataclass
class FakeAssessor:
    result: AssessmentResult = field(default_factory=lambda: PASS)
    error: Exception | None = None
    requests: list[AssessmentRequest] = field(default_factory=list)

    def assess(
        self,
        curriculum: Curriculum,
        request: AssessmentRequest,
        evaluators: Sequence[Evaluator],
    ) -> list[AssessmentResult]:
        self.requests.append(request)
        if self.error is not None:
            raise self.error
        return [self.result for _ in evaluators]


@dataclass
class FakeAgentHost:
    ensured: list[str] = field(default_factory=list)
    stopped: bool = False

    def ensure(self, curriculum: Curriculum) -> str | None:
        self.ensured.append(curriculum.id)
        return None

    def stop(self) -> None:
        self.stopped = True


class FakeChat:
    def __init__(self, *answers: str) -> None:
        self.answers = list(answers)
        self.requests: list[ChatRequest] = []

    def complete(self, request: ChatRequest) -> ChatReply:
        self.requests.append(request)
        text = self.answers.pop(0) if self.answers else "A discussion answer."
        return ChatReply(
            text=text,
            provider="fake",
            model="fake",
            latency_ms=1,
            prompt_tokens=1,
            completion_tokens=1,
        )


@dataclass
class FakeEditor:
    solution: str | None = None
    binary: bytes | None = None
    opened: list[Path] = field(default_factory=list)

    def open(self, path: Path) -> None:
        self.opened.append(path)
        target = path if path.suffix else path / "solution.py"
        if self.solution is not None:
            target.write_text(self.solution, encoding="utf-8")
        if self.binary is not None:
            target.parent.joinpath("data.bin").write_bytes(self.binary)


@pytest.fixture
def contexts(env: dict[str, str], tmp_path: Path) -> Iterator[Callable[..., Context]]:
    created: list[Context] = []

    def make(
        *,
        assessor: FakeAssessor | None = None,
        editor: Editor | None = None,
        reflection: bool = False,
        chat: Chat | None = None,
    ) -> Context:
        context = build_context()
        context.probe = FakeProbe()
        context.assessor = assessor or FakeAssessor()
        context.editor = editor or FakeEditor()
        if chat is not None:
            context.chat = chat
        created.append(context)
        source = copy_example(tmp_path, llm_review=True, name=f"example-llm-{len(created)}")
        if reflection:
            manifest = source / "curriculum.toml"
            manifest.write_text(
                manifest.read_text(encoding="utf-8") + '\n[[reflection]]\nid = "time_complexity"\n'
                'prompt = "What is the time complexity?"\n'
                '\n[[reflection]]\nid = "space_complexity"\n'
                'prompt = "What is the space complexity?"\n',
                encoding="utf-8",
            )
        assert main(["enroll", str(source)], context=context) == 0
        context.settings = context.settings_store.load()
        return context

    yield make
    for context in created:
        context.close()


def feed(monkeypatch: pytest.MonkeyPatch, *commands: str) -> list[str]:
    prompts: list[str] = []
    values = iter(commands)

    def fake_input(prompt: str = "") -> str:
        prompts.append(prompt)
        return next(values)

    monkeypatch.setattr("builtins.input", fake_input)
    return prompts


def feed_then_crash(monkeypatch: pytest.MonkeyPatch, *commands: str) -> None:
    values = iter(commands)

    def fake_input(prompt: str = "") -> str:
        try:
            return next(values)
        except StopIteration:
            raise RuntimeError("the session crashed") from None

    monkeypatch.setattr("builtins.input", fake_input)


def data_dir(env: dict[str, str]) -> Path:
    return Path(env["DOJO_DATA_DIR"])


def evidence_rows(env: dict[str, str]) -> list[tuple[str, str, str, str]]:
    connection = connect(Path(env["DOJO_DB_PATH"]))
    try:
        return [
            (row["evaluator_id"], row["assurance"], row["outcome"], row["summary"])
            for row in connection.execute("SELECT * FROM evidence")
        ]
    finally:
        connection.close()


def test_start_shows_the_statement_without_opening_the_editor(
    contexts: Callable[..., Context], monkeypatch: pytest.MonkeyPatch, capsys
) -> None:
    editor = FakeEditor()
    context = contexts(editor=editor)
    agents = FakeAgentHost()
    context.agent_host = agents
    prompts = feed(monkeypatch, "quit")

    assert main([], context=context) == 0

    output = plain(capsys.readouterr().out)
    assert prompts == [""]
    assert editor.opened == []
    assert "Shout" in output
    assert "Return text in upper case." in output
    assert "open · check · submit · learn · quit · statement · help" in output
    assert "Nothing recorded." in output
    assert agents.ensured == ["example"]
    assert context.repo.active_session("example") is None
    assert context.repo.history(20) == []


def test_check_output_is_rendered_stored_and_still_there_after_a_crash(
    env: dict[str, str],
    contexts: Callable[..., Context],
    monkeypatch: pytest.MonkeyPatch,
    capsys,
) -> None:
    editor = FakeEditor()
    context = contexts(editor=editor)
    feed_then_crash(monkeypatch, "open", "check")

    with pytest.raises(RuntimeError, match="crashed"):
        main([], context=context)

    assert "check exited 1" in plain(capsys.readouterr().out)
    active = context.repo.active_session("example")
    assert active is not None
    assert active.check_output is not None
    assert "FAIL shout('dojo')" in active.check_output
    [solution] = editor.opened
    assert solution.name == "solution.py"

    feed(monkeypatch, "quit")
    assert main([], context=context) == 0

    output = plain(capsys.readouterr().out)
    assert "Resuming the active session." in output
    assert editor.opened == [solution]
    assert len(list((data_dir(env) / "workbench" / "example" / "shout").iterdir())) == 1
    assert context.repo.active_session("example") is None


def test_a_passing_submit_records_the_attempt_evidence_card_history_and_progress(
    env: dict[str, str],
    contexts: Callable[..., Context],
    monkeypatch: pytest.MonkeyPatch,
    capsys,
) -> None:
    assessor = FakeAssessor()
    editor = FakeEditor(solution=CORRECT_SHOUT)
    context = contexts(assessor=assessor, editor=editor)

    feed(monkeypatch, "open", "check", "submit", "done")
    assert main([], context=context) == 0

    output = plain(capsys.readouterr().out)
    assert "check exited 0" in output
    assert "ok   shout('dojo')" in output
    assert "tests" in output
    assert "machine" in output
    assert "5/5 cases" in output
    assert "Grade: 3 (pass)" in output
    assert "Next review:" in output
    [request] = assessor.requests
    assert request.item == "shout"
    assert any(file.content == CORRECT_SHOUT for file in request.files)
    [card] = context.repo.cards("example")
    assert card.item == "shout"
    [record] = context.repo.history(20)
    assert record.item_title == "Shout"
    assert record.grade == 3
    assert record.outcome is Outcome.PASS
    assert evidence_rows(env) == [("tests", "machine", "pass", "5/5 cases")]
    assert context.repo.active_session("example") is None

    assert main(["history"], context=context) == 0
    history = plain(capsys.readouterr().out)
    assert "#" in history
    assert "Shout" in history
    assert "pass" in history
    assert "dojo show <n>" in history
    assert main(["show", "1"], context=context) == 0
    shown = plain(capsys.readouterr().out)
    assert "attempt #1" in shown
    assert "return text.upper()" in shown
    assert "solution.py" in shown
    assert "evidence" in shown
    assert "solution snapshots" in shown
    assert main(["progress"], context=context) == 0
    assert "1/3 done" in plain(capsys.readouterr().out)


def test_submit_asks_the_curriculum_complexity_questions_and_records_claims(
    env: dict[str, str],
    contexts: Callable[..., Context],
    monkeypatch: pytest.MonkeyPatch,
    capsys,
) -> None:
    assessor = FakeAssessor()
    context = contexts(
        assessor=assessor,
        editor=FakeEditor(solution=CORRECT_SHOUT),
        reflection=True,
    )

    feed(monkeypatch, "open", "submit", "O(n), one pass", "O(n), the set", "done")
    assert main([], context=context) == 0

    output = plain(capsys.readouterr().out)
    assert "before the review · 1/2" in output
    assert "What is the time complexity?" in output
    assert "before the review · 2/2" in output
    assert "What is the space complexity?" in output

    [request] = assessor.requests
    assert request.claims == {
        "time_complexity": "O(n), one pass",
        "space_complexity": "O(n), the set",
    }
    connection = connect(Path(env["DOJO_DB_PATH"]))
    try:
        [row] = connection.execute("SELECT claims_json FROM attempts")
    finally:
        connection.close()
    assert json.loads(row["claims_json"]) == request.claims


def test_discuss_polish_resubmit_done_saves_the_whole_session(
    env: dict[str, str],
    contexts: Callable[..., Context],
    monkeypatch: pytest.MonkeyPatch,
    capsys,
) -> None:
    chat = FakeChat(
        "not JSON",
        "First discussion answer.",
        "Polish answer.",
        "not JSON",
        "Second discussion answer.",
    )
    context = contexts(editor=FakeEditor(solution=CORRECT_SHOUT), chat=chat)

    feed(
        monkeypatch,
        "open",
        "check",
        "submit",
        "why a set?",
        "polish",
        "open",
        "does this still hold?",
        "check",
        "submit",
        "what about space?",
        "done",
    )
    assert main([], context=context) == 0

    output = plain(capsys.readouterr().out)
    assert "First discussion answer." in output
    assert "Polish answer." in output
    assert "Second discussion answer." in output
    assert "Session complete." in output

    history = context.repo.history(None)
    assert len(history) == 2
    assert [record.grade for record in history] == [3, 3]
    assert len({record.attempt_id for record in history}) == 2

    detail = context.repo.latest_attempt(history[0].id)
    assert detail is not None
    assert detail.attempt.revision == 2
    snapshots = context.repo.snapshots(history[0].id)
    reasons = [snapshot.reason for snapshot in snapshots]
    assert "start" in reasons
    assert "discussion" in reasons
    assert "polish" in reasons
    assert reasons.count("submit") == 2
    assert len(context.repo.discussion_turns(history[0].id)) == 6

    assert main(["history"], context=context) == 0
    table = plain(capsys.readouterr().out)
    assert "dojo show <n>" in table
    assert main(["history", "1"], context=context) == 0
    assert "dojo show <n>" in plain(capsys.readouterr().out)
    assert main(["history", "all"], context=context) == 0
    assert "dojo show <n>" in plain(capsys.readouterr().out)

    assert main(["show", "1"], context=context) == 0
    latest = plain(capsys.readouterr().out)
    assert "attempt #1" in latest
    assert "return text.upper()" in latest
    assert "review · advisory" not in latest  # no key: no review was stored
    assert main(["show", "2"], context=context) == 0
    first = plain(capsys.readouterr().out)
    assert "attempt #2" in first
    assert "First discussion answer." in first
    assert "Second discussion answer." in first
    assert context.repo.active_session("example") is None


def test_skipped_non_utf8_files_are_warned_about(
    contexts: Callable[..., Context], monkeypatch: pytest.MonkeyPatch, capsys
) -> None:
    context = contexts(editor=FakeEditor(solution=CORRECT_SHOUT, binary=b"\xff\xfe\x00"))

    feed(monkeypatch, "open", "submit", "done")
    assert main([], context=context) == 0

    assert "warning: not assessed (not UTF-8): data.bin" in plain(capsys.readouterr().out)


def test_a_failing_submit_records_an_attempt_without_a_card(
    contexts: Callable[..., Context], monkeypatch: pytest.MonkeyPatch, capsys
) -> None:
    context = contexts(assessor=FakeAssessor(result=FAIL))

    feed(monkeypatch, "submit", "done")
    assert main([], context=context) == 0

    output = plain(capsys.readouterr().out)
    assert "0/5 cases" in output
    assert "Grade: 1 (fail)" in output
    assert "Next review:" not in output
    assert context.repo.cards("example") == []
    [record] = context.repo.history(20)
    assert record.grade == 1
    assert record.outcome is Outcome.FAIL


def test_an_unjudged_submit_records_no_card_and_says_so(
    contexts: Callable[..., Context], monkeypatch: pytest.MonkeyPatch, capsys
) -> None:
    context = contexts(assessor=FakeAssessor(error=RuntimeError("the server died")))

    feed(monkeypatch, "submit", "done")
    assert main([], context=context) == 0

    output = plain(capsys.readouterr().out)
    assert "the server died" in output
    assert "Unjudged, no schedule change." in output
    assert context.repo.cards("example") == []
    [record] = context.repo.history(20)
    assert record.grade is None
    assert record.outcome is Outcome.UNRESOLVED


def test_quit_records_nothing(
    contexts: Callable[..., Context], monkeypatch: pytest.MonkeyPatch
) -> None:
    context = contexts()

    feed(monkeypatch, "quit")
    assert main([], context=context) == 0

    assert context.repo.history(20) == []
    assert context.repo.cards("example") == []
    assert context.repo.active_session("example") is None


def test_eof_abandons_the_session_without_an_attempt(
    contexts: Callable[..., Context], monkeypatch: pytest.MonkeyPatch, capsys
) -> None:
    context = contexts()

    def eof(prompt: str = "") -> str:
        raise EOFError

    monkeypatch.setattr("builtins.input", eof)
    assert main([], context=context) == 0

    assert "Nothing recorded." in plain(capsys.readouterr().out)
    assert context.repo.history(20) == []
    assert context.repo.active_session("example") is None


def test_keyboard_interrupt_abandons_the_session_and_returns_130(
    contexts: Callable[..., Context], monkeypatch: pytest.MonkeyPatch
) -> None:
    context = contexts()

    def interrupt(prompt: str = "") -> str:
        raise KeyboardInterrupt

    monkeypatch.setattr("builtins.input", interrupt)
    assert main([], context=context) == 130

    assert context.repo.history(20) == []
    assert context.repo.active_session("example") is None


def test_open_without_an_editor_prints_the_workspace_and_hint_then_continues(
    contexts: Callable[..., Context], monkeypatch: pytest.MonkeyPatch, capsys
) -> None:
    editor = SystemEditor()
    context = contexts(editor=editor)

    feed(monkeypatch, "open", "quit")
    assert main([], context=context) == 0

    output = plain(capsys.readouterr().out)
    assert "No editor opened:" in output
    assert "Workspace:" in output
    assert "[editor].command" in output
    assert "DOJO_EDITOR" in output
    assert "Nothing recorded." in output


def test_nothing_to_practise_reports_progress(
    contexts: Callable[..., Context], monkeypatch: pytest.MonkeyPatch, capsys
) -> None:
    editor = FakeEditor()
    context = contexts(editor=editor)
    curriculum = context.repo.curriculum("example")
    assert curriculum is not None
    now = datetime.now(UTC)
    for item in curriculum.items:
        context.repo.save_card(new_card(curriculum.id, item.id, 3, now))

    assert main([], context=context) == 0

    output = plain(capsys.readouterr().out)
    assert "Nothing to practise in dojo example." in output
    assert "Done: 3/3" in output
    assert editor.opened == []


def test_empty_and_help_print_the_help_and_other_text_asks_the_tutor(
    contexts: Callable[..., Context], monkeypatch: pytest.MonkeyPatch, capsys
) -> None:
    context = contexts()

    feed(monkeypatch, "", "help", "why is my answer wrong?", "quit")
    assert main([], context=context) == 0

    output = plain(capsys.readouterr().out)
    assert output.count("open · check · submit · learn · quit · statement · help") >= 3
    assert "tutor · withheld" in output
    assert "DOJO_API_KEY is not set" in output


def test_without_a_key_check_and_submit_still_work(
    contexts: Callable[..., Context], monkeypatch: pytest.MonkeyPatch, capsys
) -> None:
    context = contexts(editor=FakeEditor(solution=CORRECT_SHOUT))

    feed(monkeypatch, "open", "any hint?", "check", "submit", "done")
    assert main([], context=context) == 0

    output = plain(capsys.readouterr().out)
    assert "tutor · withheld" in output
    assert "DOJO_API_KEY is not set" in output
    assert "check exited 0" in output
    assert "Grade: 3 (pass)" in output
    assert "review unavailable" in output
    assert context.repo.active_session("example") is None
    assert context.repo.history(20)[0].grade == 3

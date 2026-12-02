"""The practice session with agents, driven by a scripted Chat double.

No network and no key: the double answers in order and records every request, so the
tests can assert what each role saw as well as what the session stored.
"""

import hashlib
import json
from collections.abc import Callable, Iterator, Sequence
from dataclasses import dataclass, field, replace
from pathlib import Path

import pytest

from dojo.adapters.llm.mock import TEACHER_ANSWER, TUTOR_ANSWER
from dojo.adapters.sqlite import connect
from dojo.adapters.toml_settings import TomlSettingsStore
from dojo.app.a2a import A2AReviewOutcome
from dojo.app.ai.request import prompt_sha256
from dojo.app.llm import ChatError, ChatReply, ChatRequest
from dojo.app.ports import Editor
from dojo.domain.catalog import Agent, Capability, Curriculum, Evaluator
from dojo.domain.settings import DEFAULT_SETTINGS, Settings
from dojo.protocol.contracts import (
    AssessmentRequest,
    AssessmentResult,
    ReviewRequest,
    ReviewResult,
)
from dojo.runtime.cli import main
from dojo.runtime.compose import Context, build_context
from integration.support import copy_example, plain

REPO_ROOT = Path(__file__).resolve().parents[2]
EXAMPLE = REPO_ROOT / "curriculum-kit" / "example"
CORRECT_SHOUT = "def shout(text: str) -> str:\n    return text.upper()\n"
PASS = AssessmentResult(outcome="pass", score=1.0, summary="5/5 cases", details={})
REVIEW = {
    "summary": "A clear solution.",
    "strengths": ["readable"],
    "improvements": ["name the helper"],
    "next_steps": ["try a set for dedupe"],
    "quality": 0.75,
}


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
    requests: list[AssessmentRequest] = field(default_factory=list)

    def assess(
        self,
        curriculum: Curriculum,
        request: AssessmentRequest,
        evaluators: Sequence[Evaluator],
    ) -> list[AssessmentResult]:
        self.requests.append(request)
        return [self.result for _ in evaluators]


@dataclass
class FakeEditor:
    solution: str | None = None
    opened: list[Path] = field(default_factory=list)

    def open(self, path: Path) -> None:
        self.opened.append(path)
        if self.solution is not None:
            target = path if path.suffix else path / "solution.py"
            target.write_text(self.solution, encoding="utf-8")


class ScriptedChat:
    """A `Chat` double: replies in order, records every request, raises scripted errors."""

    def __init__(self, *replies: ChatReply | Exception) -> None:
        self.replies = list(replies)
        self.requests: list[ChatRequest] = []

    def complete(self, request: ChatRequest) -> ChatReply:
        self.requests.append(request)
        if not self.replies:
            raise AssertionError("ScriptedChat has no scripted reply left")
        reply = self.replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        return reply


def text_reply(text: str) -> ChatReply:
    return ChatReply(
        text=text,
        provider="scripted",
        model="test-model",
        latency_ms=7,
        prompt_tokens=11,
        completion_tokens=5,
    )


def json_reply(payload: object) -> ChatReply:
    return text_reply(json.dumps(payload))


def contents(chat: ScriptedChat) -> str:
    return "\n".join(message.content for request in chat.requests for message in request.messages)


@dataclass
class FakeA2A:
    """An `A2AReviewer` double; no agent server is started in the offline suite."""

    error: str | None = None
    calls: list[tuple[Agent, str, ReviewRequest]] = field(default_factory=list)

    def skills(self, agent: Agent) -> frozenset[str]:
        return frozenset({"review"})

    def review(self, agent: Agent, skill: str, request: ReviewRequest) -> A2AReviewOutcome:
        self.calls.append((agent, skill, request))
        if self.error is not None:
            return A2AReviewOutcome(
                result=None,
                error=self.error,
                latency_ms=12,
                prompt_sha256="0" * 64,
                agent=agent.id,
                skill=skill,
            )
        return A2AReviewOutcome(
            result=ReviewResult.model_validate(REVIEW),
            error=None,
            latency_ms=42,
            prompt_sha256=hashlib.sha256(request.model_dump_json().encode("utf-8")).hexdigest(),
            agent=agent.id,
            skill=skill,
        )


@pytest.fixture
def contexts(env: dict[str, str], tmp_path: Path) -> Iterator[Callable[..., Context]]:
    created: list[Context] = []

    def make(
        *,
        assessor: FakeAssessor | None = None,
        editor: Editor | None = None,
        chat: ScriptedChat | None = None,
        settings: Settings | None = None,
        llm_review: bool = False,
    ) -> Context:
        if settings is not None:
            TomlSettingsStore(Path(env["DOJO_CONFIG_DIR"]) / "settings.toml").save(settings)
        context = build_context()
        context.probe = FakeProbe()
        context.agent_probe = FakeA2A()
        context.assessor = assessor or FakeAssessor()
        context.editor = editor or FakeEditor()
        if chat is not None:
            context.chat = chat
        source = (
            copy_example(tmp_path, llm_review=True, name=f"example-llm-{len(created)}")
            if llm_review
            else EXAMPLE
        )
        created.append(context)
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


def rows(env: dict[str, str], sql: str, params: tuple[object, ...] = ()) -> list[tuple]:
    connection = connect(Path(env["DOJO_DB_PATH"]))
    try:
        return [tuple(row) for row in connection.execute(sql, params)]
    finally:
        connection.close()


def sessions(env: dict[str, str]) -> list[tuple]:
    return rows(
        env,
        "SELECT session_id, status, hint_level FROM sessions ORDER BY started_at, session_id",
    )


def turns(env: dict[str, str], session_id: str) -> list[tuple]:
    return rows(
        env,
        "SELECT role, content FROM session_turns WHERE session_id = ? ORDER BY turn_id",
        (session_id,),
    )


def ai_calls(env: dict[str, str]) -> list[tuple]:
    return rows(
        env,
        "SELECT purpose, provider, model, prompt_sha256, latency_ms, prompt_tokens, "
        "completion_tokens, session_id, created_at FROM ai_calls ORDER BY call_id",
    )


def change_capability(context: Context, name: str, capability: Capability) -> None:
    curriculum = context.repo.curriculum("example")
    assert curriculum is not None
    context.repo.save_curriculum(
        replace(curriculum, capabilities={**curriculum.capabilities, name: capability})
    )


def use_a2a_review(
    context: Context, *, agent: str = "reviewer", skill: str | None = "review"
) -> None:
    curriculum = context.repo.curriculum("example")
    assert curriculum is not None
    context.repo.save_curriculum(
        replace(
            curriculum,
            capabilities={
                **curriculum.capabilities,
                "review": Capability(impl="a2a", agent=agent, skill=skill),
            },
            agents={"reviewer": Agent(id="reviewer", url="http://127.0.0.1:8765/")},
        )
    )


def test_a_tutor_answer_is_delivered_stored_and_advances_the_level(
    contexts: Callable[..., Context], env: dict[str, str], monkeypatch: pytest.MonkeyPatch, capsys
) -> None:
    chat = ScriptedChat(
        text_reply("Which collection would drop the repeats?"),
        json_reply({"verdict": "allow", "reason": "within the level"}),
    )
    context = contexts(chat=chat)

    feed(monkeypatch, "why does a set help here?", "quit")
    assert main([], context=context) == 0

    output = plain(capsys.readouterr().out)
    assert "tutor · level 0 (articulate)" in output
    assert "Which collection would drop the repeats?" in output
    [request, audit] = chat.requests
    assert request.purpose == "tutor"
    assert audit.purpose == "auditor"

    [(session_id, status, level)] = sessions(env)
    assert status == "abandoned"
    assert level == 1
    assert "tutor" in [snapshot.reason for snapshot in context.repo.snapshots(session_id)]
    assert turns(env, session_id) == [
        ("student", "why does a set help here?"),
        ("tutor", "Which collection would drop the repeats?"),
    ]
    calls = ai_calls(env)
    assert [call[0] for call in calls] == ["tutor", "auditor"]
    for call, sent in zip(calls, chat.requests, strict=True):
        assert call[1:3] == ("scripted", "test-model")
        assert call[3] == prompt_sha256(sent.messages)
        assert call[4:7] == (7, 11, 5)
        assert call[7] == session_id
        assert call[8]


def test_the_tutor_sees_the_current_solution(
    contexts: Callable[..., Context], monkeypatch: pytest.MonkeyPatch
) -> None:
    chat = ScriptedChat(
        text_reply("Your set check is the right shape."),
        json_reply({"verdict": "allow"}),
    )
    context = contexts(chat=chat, editor=FakeEditor(solution=CORRECT_SHOUT))

    feed(monkeypatch, "open", "why does a set help here?", "quit")
    assert main([], context=context) == 0

    sent = contents(chat)
    assert CORRECT_SHOUT in sent
    assert "Student's current solution (solution.py)" in sent


def test_a_blocked_answer_is_withheld_and_the_level_is_unchanged(
    contexts: Callable[..., Context], env: dict[str, str], monkeypatch: pytest.MonkeyPatch, capsys
) -> None:
    chat = ScriptedChat(
        text_reply("Use a set comprehension."),
        json_reply({"verdict": "block", "reason": "reveals the answer"}),
    )
    context = contexts(chat=chat)

    feed(monkeypatch, "Just give me the answer", "quit")
    assert main([], context=context) == 0

    output = plain(capsys.readouterr().out)
    assert "tutor · withheld" in output
    assert "reveals the answer" in output
    assert "hint level is unchanged" in output
    [(session_id, _, level)] = sessions(env)
    assert level == 0
    assert turns(env, session_id) == [("student", "Just give me the answer")]
    assert [call[0] for call in ai_calls(env)] == ["tutor", "auditor"]


def test_a_malformed_audit_withholds_and_says_the_leak_check_failed(
    contexts: Callable[..., Context], env: dict[str, str], monkeypatch: pytest.MonkeyPatch, capsys
) -> None:
    chat = ScriptedChat(
        text_reply("Try the smallest input."),
        text_reply("not JSON"),
        text_reply("still not JSON"),
    )
    context = contexts(chat=chat)

    feed(monkeypatch, "any hint?", "quit")
    assert main([], context=context) == 0

    output = plain(capsys.readouterr().out)
    assert "tutor · withheld (leak check failed)" in output
    assert "leak check failed" in output
    assert "hint level is unchanged" in output
    [(session_id, _, level)] = sessions(env)
    assert level == 0
    assert turns(env, session_id) == [("student", "any hint?")]
    calls = ai_calls(env)
    assert [call[0] for call in calls] == ["tutor", "auditor"]
    assert len(chat.requests) == 3


def test_a_gateway_error_does_not_block_check_or_submit(
    contexts: Callable[..., Context], env: dict[str, str], monkeypatch: pytest.MonkeyPatch, capsys
) -> None:
    chat = ScriptedChat(ChatError("the gateway is down"), ChatError("the gateway is down"))
    context = contexts(chat=chat, editor=FakeEditor(solution=CORRECT_SHOUT), llm_review=True)

    feed(monkeypatch, "open", "any hint?", "check", "submit", "done")
    assert main([], context=context) == 0

    output = plain(capsys.readouterr().out)
    assert "tutor is unavailable: the gateway is down" in output
    assert "check exited 0" in output
    assert "Grade: 3 (pass)" in output
    assert "review unavailable: the reviewer is unavailable: the gateway is down" in output
    assert ai_calls(env) == []
    assert context.repo.history(20)[0].grade == 3


def test_an_unavailable_tutor_capability_prints_and_keeps_the_session(
    contexts: Callable[..., Context], env: dict[str, str], monkeypatch: pytest.MonkeyPatch, capsys
) -> None:
    chat = ScriptedChat()
    context = contexts(chat=chat)
    change_capability(context, "assist", Capability(impl="mcp", tool="tutor.make"))

    feed(monkeypatch, "any hint?", "check", "quit")
    assert main([], context=context) == 0

    output = plain(capsys.readouterr().out)
    assert "AI unavailable" in output
    assert "not available in this phase" in output
    assert "check exited" in output
    assert ai_calls(env) == []
    assert turns(env, sessions(env)[0][0]) == []


def test_learn_asks_the_teacher_and_practice_starts_a_fresh_session(
    contexts: Callable[..., Context], env: dict[str, str], monkeypatch: pytest.MonkeyPatch, capsys
) -> None:
    chat = ScriptedChat(text_reply("A hash table maps keys to values through a hash."))
    context = contexts(chat=chat)

    prompts = feed(monkeypatch, "learn", "what is a hash table?", "practice", "quit")
    assert main([], context=context) == 0

    output = plain(capsys.readouterr().out)
    assert "learn · dojo example · Basics" in output
    assert "Warm up with strings and loops." in output
    assert "teacher · Basics" in output
    assert "A hash table maps keys to values through a hash." in output
    assert "Starting a fresh practice session." in output
    assert "practice · done · quit · help" in output
    assert "learn> " in output
    assert prompts == [""] * 4

    [request] = chat.requests
    assert request.purpose == "teacher"
    assert request.messages[-1].content == "what is a hash table?"
    sent = contents(chat)
    assert "Return `text` in upper case." not in sent
    assert "starter file" not in sent
    assert "solution.py" not in sent
    assert "shout" not in sent.lower()

    found = sessions(env)
    assert len(found) == 2
    assert {status for _, status, _ in found} == {"abandoned"}
    [call] = ai_calls(env)
    assert call[0] == "teacher"
    assert call[7] == found[0][0]
    assert turns(env, found[0][0]) == []


def test_the_teacher_summary_reports_progress_and_no_item_material(
    contexts: Callable[..., Context], env: dict[str, str], monkeypatch: pytest.MonkeyPatch, capsys
) -> None:
    chat = ScriptedChat(json_reply(REVIEW), text_reply("A primer for the next topic."))
    context = contexts(chat=chat, editor=FakeEditor(solution=CORRECT_SHOUT), llm_review=True)

    feed(monkeypatch, "submit", "done")
    assert main([], context=context) == 0
    capsys.readouterr()

    feed(monkeypatch, "learn", "teach me the topic", "quit")
    assert main([], context=context) == 0

    output = plain(capsys.readouterr().out)
    assert "1/3 exercises done. Recent grades, newest first: 3/4." in output
    teacher_context = "\n".join(message.content for message in chat.requests[-1].messages)
    assert "1/3 exercises done" in teacher_context
    assert "3/4" in teacher_context
    assert "Sum the evens" not in teacher_context
    assert "sum of the even" not in teacher_context
    assert "sum_evens" not in teacher_context
    assert "Return text in upper case." not in teacher_context


def test_learn_with_an_unavailable_teacher_does_not_abandon_the_session(
    contexts: Callable[..., Context], env: dict[str, str], monkeypatch: pytest.MonkeyPatch, capsys
) -> None:
    context = contexts(chat=ScriptedChat())
    change_capability(context, "instruct", Capability(impl="a2a", agent="teacher", skill="teach"))

    feed(monkeypatch, "learn", "quit")
    assert main([], context=context) == 0

    output = plain(capsys.readouterr().out)
    assert "AI unavailable" in output
    assert "not available in this phase" in output
    assert "learn · dojo example" not in output
    assert ai_calls(env) == []
    [(_, status, _)] = sessions(env)
    assert status == "abandoned"


def test_a_failed_teacher_call_keeps_the_learn_loop(
    contexts: Callable[..., Context], env: dict[str, str], monkeypatch: pytest.MonkeyPatch, capsys
) -> None:
    chat = ScriptedChat(ChatError("teacher down"), text_reply("A primer after all."))
    context = contexts(chat=chat)

    feed(monkeypatch, "learn", "first question", "second question", "quit")
    assert main([], context=context) == 0

    output = plain(capsys.readouterr().out)
    assert "teacher unavailable: the teacher is unavailable: teacher down" in output
    assert "A primer after all." in output
    [call] = ai_calls(env)
    assert call[0] == "teacher"
    assert call[7] == sessions(env)[0][0]
    assert chat.requests[-1].messages[-1].content == "second question"


def test_eof_in_the_learn_loop_exits_normally(
    contexts: Callable[..., Context], env: dict[str, str], monkeypatch: pytest.MonkeyPatch, capsys
) -> None:
    context = contexts(chat=ScriptedChat())
    values = iter(["learn"])

    def fake_input(prompt: str = "") -> str:
        try:
            return next(values)
        except StopIteration:
            raise EOFError from None

    monkeypatch.setattr("builtins.input", fake_input)
    assert main([], context=context) == 0

    assert "Left learn." in plain(capsys.readouterr().out)
    [(_, status, _)] = sessions(env)
    assert status == "abandoned"


def test_keyboard_interrupt_in_the_learn_loop_returns_130(
    contexts: Callable[..., Context], env: dict[str, str], monkeypatch: pytest.MonkeyPatch
) -> None:
    context = contexts(chat=ScriptedChat())
    values = iter(["learn"])

    def fake_input(prompt: str = "") -> str:
        try:
            return next(values)
        except StopIteration:
            raise KeyboardInterrupt from None

    monkeypatch.setattr("builtins.input", fake_input)
    assert main([], context=context) == 130

    [(_, status, _)] = sessions(env)
    assert status == "abandoned"


def test_a_valid_review_is_stored_rendered_and_advisory(
    contexts: Callable[..., Context], env: dict[str, str], monkeypatch: pytest.MonkeyPatch, capsys
) -> None:
    chat = ScriptedChat(json_reply(REVIEW))
    context = contexts(chat=chat, editor=FakeEditor(solution=CORRECT_SHOUT), llm_review=True)

    feed(monkeypatch, "submit", "done")
    assert main([], context=context) == 0

    output = plain(capsys.readouterr().out)
    assert "Grade: 3 (pass)" in output
    assert "review · advisory, the grade stands" in output
    assert "A clear solution." in output
    assert "readable" in output
    assert "name the helper" in output
    assert "try a set for dedupe" in output
    assert "Quality." in output and "0.75 / 1" in output

    [(attempt_id, agent, content)] = rows(env, "SELECT attempt_id, agent, content FROM reviews")
    [(stored_attempt_id,)] = rows(env, "SELECT attempt_id FROM attempts")
    assert attempt_id == stored_attempt_id
    assert agent == "reviewer"
    assert ReviewResult.model_validate_json(content).summary == "A clear solution."
    assert context.repo.history(20)[0].grade == 3
    assert len(context.repo.cards("example")) == 1
    [call] = ai_calls(env)
    assert call[0] == "reviewer"


def test_an_invalid_review_stores_nothing_and_keeps_the_attempt(
    contexts: Callable[..., Context], env: dict[str, str], monkeypatch: pytest.MonkeyPatch, capsys
) -> None:
    chat = ScriptedChat(text_reply("not JSON"))
    context = contexts(chat=chat, editor=FakeEditor(solution=CORRECT_SHOUT), llm_review=True)

    feed(monkeypatch, "submit", "done")
    assert main([], context=context) == 0

    output = plain(capsys.readouterr().out)
    assert "Grade: 3 (pass)" in output
    assert "review unavailable: the review is unusable" in output
    assert "invalid review JSON" in output
    assert rows(env, "SELECT attempt_id FROM reviews") == []
    [(grade,)] = rows(env, "SELECT grade FROM attempts")
    assert grade == 3
    assert len(context.repo.cards("example")) == 1
    assert ai_calls(env) == []


def test_an_unavailable_reviewer_prints_and_stores_nothing(
    contexts: Callable[..., Context], env: dict[str, str], monkeypatch: pytest.MonkeyPatch, capsys
) -> None:
    context = contexts(chat=ScriptedChat(), editor=FakeEditor(solution=CORRECT_SHOUT))
    change_capability(context, "review", Capability(impl="mcp", tool="review.make"))

    feed(monkeypatch, "submit", "done")
    assert main([], context=context) == 0

    output = plain(capsys.readouterr().out)
    assert "Grade: 3 (pass)" in output
    assert "review unavailable" in output
    assert "not available in this phase" in output
    assert rows(env, "SELECT attempt_id FROM reviews") == []
    assert ai_calls(env) == []
    [(grade,)] = rows(env, "SELECT grade FROM attempts")
    assert grade == 3


def test_an_a2a_review_is_requested_stored_and_advisory(
    contexts: Callable[..., Context], env: dict[str, str], monkeypatch: pytest.MonkeyPatch, capsys
) -> None:
    context = contexts(chat=ScriptedChat(), editor=FakeEditor(solution=CORRECT_SHOUT))
    fake = FakeA2A()
    context.a2a = fake
    use_a2a_review(context)

    feed(monkeypatch, "open", "submit", "done")
    assert main([], context=context) == 0

    output = plain(capsys.readouterr().out)
    assert "Grade: 3 (pass)" in output
    assert "review · advisory, the grade stands" in output
    assert "A clear solution." in output

    [call] = fake.calls
    agent, skill, request = call
    assert (agent.id, agent.url, skill) == ("reviewer", "http://127.0.0.1:8765/", "review")
    assert request.contract == "review.v1"
    assert request.curriculum == "example"
    assert request.item == "shout"
    assert "upper case" in request.statement
    files = {file.path: file.content for file in request.files}
    assert files["solution.py"] == CORRECT_SHOUT
    assert "check.py" not in files
    assert [(item.evaluator, item.assurance, item.outcome) for item in request.evidence] == [
        ("tests", "machine", "pass")
    ]
    assert request.grade == 3
    assert dict(request.claims) == {}

    [(attempt_id,)] = rows(env, "SELECT attempt_id FROM reviews")
    [(stored_attempt_id,)] = rows(env, "SELECT attempt_id FROM attempts")
    assert attempt_id == stored_attempt_id
    [(_, agent_name, content)] = rows(env, "SELECT attempt_id, agent, content FROM reviews")
    assert agent_name == "reviewer/review"
    assert ReviewResult.model_validate_json(content).summary == "A clear solution."
    assert context.repo.history(20)[0].grade == 3
    assert len(context.repo.cards("example")) == 1

    [call] = ai_calls(env)
    assert call[0:3] == ("reviewer", "a2a", "reviewer/review")
    assert call[3] == hashlib.sha256(request.model_dump_json().encode("utf-8")).hexdigest()
    assert call[4:7] == (42, None, None)
    assert call[7] is not None
    assert call[8]


def test_an_a2a_review_failure_keeps_the_attempt_and_stores_nothing(
    contexts: Callable[..., Context], env: dict[str, str], monkeypatch: pytest.MonkeyPatch, capsys
) -> None:
    context = contexts(chat=ScriptedChat(), editor=FakeEditor(solution=CORRECT_SHOUT))
    context.a2a = FakeA2A(error="the agent is down")
    use_a2a_review(context)

    feed(monkeypatch, "submit", "done")
    assert main([], context=context) == 0

    output = plain(capsys.readouterr().out)
    assert "Grade: 3 (pass)" in output
    assert "review unavailable: the agent is down" in output
    assert rows(env, "SELECT attempt_id FROM reviews") == []
    assert ai_calls(env) == []
    [(grade,)] = rows(env, "SELECT grade FROM attempts")
    assert grade == 3
    assert len(context.repo.cards("example")) == 1


def test_an_a2a_review_without_a_declared_agent_degrades(
    contexts: Callable[..., Context], env: dict[str, str], monkeypatch: pytest.MonkeyPatch, capsys
) -> None:
    context = contexts(chat=ScriptedChat(), editor=FakeEditor(solution=CORRECT_SHOUT))
    fake = FakeA2A()
    context.a2a = fake
    use_a2a_review(context, agent="ghost")

    feed(monkeypatch, "submit", "done")
    assert main([], context=context) == 0

    output = plain(capsys.readouterr().out)
    assert "review unavailable" in output
    assert "unknown agent 'ghost'" in output
    assert fake.calls == []
    assert rows(env, "SELECT attempt_id FROM reviews") == []
    assert ai_calls(env) == []
    [(grade,)] = rows(env, "SELECT grade FROM attempts")
    assert grade == 3


def test_an_a2a_review_without_a_skill_degrades(
    contexts: Callable[..., Context], env: dict[str, str], monkeypatch: pytest.MonkeyPatch, capsys
) -> None:
    context = contexts(chat=ScriptedChat(), editor=FakeEditor(solution=CORRECT_SHOUT))
    fake = FakeA2A()
    context.a2a = fake
    use_a2a_review(context, skill=None)

    feed(monkeypatch, "submit", "done")
    assert main([], context=context) == 0

    output = plain(capsys.readouterr().out)
    assert "review unavailable" in output
    assert "declares no skill" in output
    assert fake.calls == []
    assert rows(env, "SELECT attempt_id FROM reviews") == []
    assert ai_calls(env) == []


def test_ai_provenance_covers_every_role_and_session(
    contexts: Callable[..., Context], env: dict[str, str], monkeypatch: pytest.MonkeyPatch
) -> None:
    chat = ScriptedChat(
        text_reply("Which collection would help?"),
        json_reply({"verdict": "allow"}),
        text_reply("A topic primer."),
        json_reply(REVIEW),
    )
    context = contexts(chat=chat, editor=FakeEditor(solution=CORRECT_SHOUT), llm_review=True)

    feed(monkeypatch, "question?", "learn", "teach me the topic", "practice", "submit", "done")
    assert main([], context=context) == 0

    calls = ai_calls(env)
    assert [call[0] for call in calls] == ["tutor", "auditor", "teacher", "reviewer"]
    for call in calls:
        assert call[1] == "scripted"
        assert call[2] == "test-model"
        assert len(call[3]) == 64
        assert call[4:7] == (7, 11, 5)
        assert call[7] is not None
        assert call[8]

    found = sessions(env)
    assert [status for _, status, _ in found] == ["abandoned", "completed"]
    assert [level for _, _, level in found] == [1, 0]
    assert calls[0][7] == calls[1][7] == calls[2][7] == found[0][0]
    assert calls[3][7] == found[1][0]
    assert turns(env, found[0][0]) == [
        ("student", "question?"),
        ("tutor", "Which collection would help?"),
    ]
    assert turns(env, found[1][0]) == []
    assert len(rows(env, "SELECT attempt_id FROM reviews")) == 1


def test_the_mock_provider_runs_the_demo_end_to_end(
    contexts: Callable[..., Context], env: dict[str, str], monkeypatch: pytest.MonkeyPatch, capsys
) -> None:
    context = contexts(
        settings=replace(DEFAULT_SETTINGS, provider="mock"),
        editor=FakeEditor(solution=CORRECT_SHOUT),
        llm_review=True,
    )

    feed(
        monkeypatch,
        "why does a set help here?",
        "learn",
        "what is a hash table?",
        "practice",
        "open",
        "check",
        "submit",
        "done",
    )
    assert main([], context=context) == 0

    output = plain(capsys.readouterr().out)
    assert "tutor · level 0 (articulate)" in output
    assert TUTOR_ANSWER in output
    assert "learn · dojo example · Basics" in output
    assert TEACHER_ANSWER in output
    assert "check exited 0" in output
    assert "Grade: 3 (pass)" in output
    assert "The submission addresses the task; this is a mock review." in output

    assert [call[0] for call in ai_calls(env)] == ["tutor", "auditor", "teacher", "reviewer"]
    found = sessions(env)
    assert len(found) == 2
    assert turns(env, found[0][0]) == [
        ("student", "why does a set help here?"),
        ("tutor", TUTOR_ANSWER),
    ]
    [(_, agent, content)] = rows(env, "SELECT attempt_id, agent, content FROM reviews")
    assert agent == "reviewer"
    assert ReviewResult.model_validate_json(content).summary.startswith(
        "The submission addresses the task"
    )

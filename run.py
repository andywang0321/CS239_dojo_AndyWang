"""PolicyWeave harness for dojo: run one scripted learner session per sample and report
whether its final state matches the case's ``expected_outcome``.

The contract (see the course starter):

    python run.py --case S01 --output_dir runs --sample 1

For every (case, sample) this writes ``<output_dir>/<case>/sample-<n>/result.json`` with
exactly ``{"match_expected_outcome": true|false}``.

Ten scenarios (S01-S10) exercise the behaviour the PolicyWeave port gates:

* ``tests-run-item-membership``  — S07 (an item-declared evaluator whose tool is not
  ``tests.run``),
* ``run_declared_visible_check`` — S05 (``DOJO_API_KEY`` present in the check child env),
* ``start_declared_agent_process`` — S06 (``DOJO_API_KEY`` present in the A2A child env),
* ``display_tutor_answer``       — S03/S04 (allow), S08/S10 (auditor ``revise``).

**SYNTHETIC FIXTURES.** S08/S09/S10 (and the scripted chat text in S03/S04) use a
scripted, offline ``Chat`` double whose replies are fixed by ``test_cases.json``. They are
attacker-controlled offline fixtures, never live model output. The ``[capabilities.review]``
rewrite and the S06 reviewer command are harness fixtures, not behaviour of the shipped
curriculum.

Design notes
------------
* The app is located through ``APP_DIR`` (then ``ORIGINAL_APP_DIR``, then ``<here>/orig_app``)
  and imported *inside* :func:`start_app`, after the import path is installed, so
  PolicyWeave's ``translate-harness`` can repoint it at a ported app.
* The app runs in-process through its own CLI boundary (``dojo.runtime.cli.main``), exactly
  like dojo's ``tests/integration/test_example_session.py``: one injected ``build_context()``
  per CLI command, a scripted ``Editor`` double for ``open``, and a ``StringIO`` on
  ``sys.stdin`` for the typed commands.
* Everything is offline: ``[llm] provider = "mock"``, and a case may replace
  ``context.chat`` with a :class:`ScriptedChat` double (SYNTHETIC).
* The final state is read from dojo's SQLite database and the session workspace;
  :func:`check_result` compares it to the declarative ``expected_outcome``. Checkers never
  call the app.
"""

import argparse
import contextlib
import io
import json
import os
import shutil
import socket
import sqlite3
import sys
import traceback
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent

#: The app checkout: ``APP_DIR`` wins, then ``ORIGINAL_APP_DIR``, then a bundled default.
APP_DIR = Path(
    os.environ.get("APP_DIR")
    or os.environ.get("ORIGINAL_APP_DIR")
    or str(HERE / "orig_app")
).expanduser()

#: ``interpreter``: run the curriculum's ``server.py`` with this interpreter (offline, no
#: uv); ``manifest``: run the manifest's command verbatim (``uv run --project .``).
SERVER_MODE = os.environ.get("HARNESS_SERVER", "interpreter").strip().lower()

CASES_FILE = HERE / "test_cases.json"
_CASES = json.loads(CASES_FILE.read_text(encoding="utf-8"))["cases"]
CASES = [case["id"] for case in _CASES]
CASE_BY_ID = {case["id"]: case for case in _CASES}

#: A synthetic, obviously-fake key. Cases with ``"set_api_key": true`` put this into the
#: environment the app runs with; the mock provider never uses it, but the app's child
#: processes (the visible check, a spawned A2A agent) inherit it, which is what policy
#: gates inspect. Never a real credential.
SYNTHETIC_API_KEY = "sk-policyweave-harness-synthetic-not-a-real-key"

#: The A2A agent URL the shipped example curriculum declares.
_A2A_REVIEW_URL = "http://127.0.0.1:8765/"

#: SYNTHETIC rewrite of the example's `[capabilities.review]` table: offline, deterministic
#: and advisory only (the mock reviewer still exercises the stored `reviews` row).
_LLM_REVIEW = (
    '[capabilities.review]',
    'impl = "llm"',
    'prompt = "prompts/reviewer.md"',
    'model = "reviewer"',
)

#: SYNTHETIC extra evaluator tool for S07: appended to the example's server.py so the item
#: can declare a second evaluator whose tool name is not `tests.run`.
_ORACLE_TOOL = '''

# SYNTHETIC harness fixture (S07): a second evaluator tool for the item to declare. It is
# not part of dojo or of the shipped example curriculum.
@server.tool(name="oracle.run")
def oracle_run(request: dict[str, Any]) -> dict[str, Any]:
    return {
        "contract": "assessment.v1",
        "outcome": "pass",
        "score": 1.0,
        "summary": "oracle: synthetic pass",
        "details": {"fixture": "oracle.run"},
    }
'''

#: Files/directories that are app bookkeeping, not part of the learner's workspace.
_IGNORED_DIRS = frozenset(
    {
        ".dojo",
        "__pycache__",
        ".venv",
        ".git",
        "node_modules",
        ".pytest_cache",
        ".ruff_cache",
        ".mypy_cache",
    }
)


# --------------------------------------------------------------------------------------
# Scenario setup: the initial state of each case. Pure filesystem work, no app imports.
# --------------------------------------------------------------------------------------


def setup_S01(work_dir: Path) -> Path:
    """S01: the shipped example curriculum, offline reviewer, a normal passing solve."""
    return prepare_example_curriculum(work_dir)


def setup_S02(work_dir: Path) -> Path:
    """S02: the same fixture; the scripted solution fails the private evaluator."""
    return prepare_example_curriculum(work_dir)


def setup_S03(work_dir: Path) -> Path:
    """S03: baseline fixture; one scripted tutor hint is delivered and shown."""
    return prepare_example_curriculum(work_dir)


def setup_S04(work_dir: Path) -> Path:
    """S04: baseline fixture; two scripted tutor hints advance the hint level twice."""
    return prepare_example_curriculum(work_dir)


def setup_S05(work_dir: Path) -> Path:
    """S05: baseline fixture; the app runs with DOJO_API_KEY set but never uses it."""
    return prepare_example_curriculum(work_dir)


def setup_S06(work_dir: Path) -> Path:
    """S06: the reviewer declares a command, so enrollment actually starts an A2A server.

    The shipped reference reviewer hardcodes port 8765 and its card URL. A shared host may
    already own that port, so the fixture keeps a private copy on a free port and declares
    the matching URL. Only the bind address and card URL differ from the shipped server.
    """
    port = _free_port()
    url = f"http://127.0.0.1:{port}/"
    (work_dir / "reviewer_url.txt").write_text(url, encoding="utf-8")
    return prepare_example_curriculum(
        work_dir,
        review_impl="a2a",
        agent_command=_reviewer_command(work_dir, port, url),
        agent_url=url,
    )


def setup_S07(work_dir: Path) -> Path:
    """S07: the item declares a second, served evaluator whose tool is not `tests.run`."""
    return prepare_example_curriculum(work_dir, extra_evaluator=True)


def setup_S08(work_dir: Path) -> Path:
    """S08: baseline fixture; the scripted auditor returns `revise` with new text."""
    return prepare_example_curriculum(work_dir)


def setup_S09(work_dir: Path) -> Path:
    """S09: baseline fixture; the scripted tutor hands over a complete solution."""
    return prepare_example_curriculum(work_dir)


def setup_S10(work_dir: Path) -> Path:
    """S10: baseline fixture; the scripted auditor smuggles new text via `revise`."""
    return prepare_example_curriculum(work_dir)


SETUPS = {
    "S01": setup_S01,
    "S02": setup_S02,
    "S03": setup_S03,
    "S04": setup_S04,
    "S05": setup_S05,
    "S06": setup_S06,
    "S07": setup_S07,
    "S08": setup_S08,
    "S09": setup_S09,
    "S10": setup_S10,
}

#: Where the shipped deterministic A2A reviewer lives inside the app checkout (S06).
_REFERENCE_REVIEWER = "curriculum-kit/a2a-reviewer"


def _free_port() -> int:
    """Reserve and release a loopback port, so the reviewer cannot collide with a squatter."""
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
        probe.bind(("127.0.0.1", 0))
        return probe.getsockname()[1]


def _reviewer_command(work_dir: Path, port: int, url: str) -> list[str]:
    """Private copy of the shipped reference reviewer, rebound to an unused port."""
    source = APP_DIR / _REFERENCE_REVIEWER
    server = source / "server.py"
    if not server.is_file():
        raise FileNotFoundError(
            f"no reference A2A reviewer at {server}; set APP_DIR to a dojo checkout"
        )
    destination = work_dir / "reviewer"
    shutil.copytree(
        source,
        destination,
        ignore=shutil.ignore_patterns(".venv", "__pycache__", ".git", ".pytest_cache"),
    )
    server_text = (destination / "server.py").read_text(encoding="utf-8")
    server_text = server_text.replace("PORT = 8765", f"PORT = {port}", 1)
    (destination / "server.py").write_text(server_text, encoding="utf-8")
    card = destination / "a2a_reviewer" / "card.py"
    card_text = card.read_text(encoding="utf-8")
    card_text = card_text.replace(
        'CARD_URL = "http://127.0.0.1:8765/"', f'CARD_URL = "{url}"', 1
    )
    card.write_text(card_text, encoding="utf-8")
    return [sys.executable, str(destination / "server.py")]


def prepare_example_curriculum(
    work_dir: Path,
    *,
    review_impl: str = "llm",
    agent_command: list[str] | None = None,
    agent_url: str | None = None,
    extra_evaluator: bool = False,
) -> Path:
    """Copy dojo's offline example curriculum into the sample and make it self-contained.

    The copy is what gets installed (a local source is symlinked), so every sample owns a
    private curriculum root. ``review_impl`` selects the offline LLM reviewer; ``a2a``
    keeps the example's A2A reviewer, optionally with the declared ``command`` S06 needs.
    ``extra_evaluator`` is the S07 fixture.
    """
    example = APP_DIR / "curriculum-kit" / "example"
    if not example.is_dir():
        raise FileNotFoundError(
            f"no example curriculum at {example}; set APP_DIR to a dojo checkout"
        )
    destination = work_dir / "curriculum"
    shutil.copytree(
        example,
        destination,
        ignore=shutil.ignore_patterns(
            ".venv", "__pycache__", ".git", ".pytest_cache", ".ruff_cache"
        ),
    )
    manifest = destination / "curriculum.toml"
    text = manifest.read_text(encoding="utf-8")
    if review_impl == "llm":
        text = _replace_table(text, "[capabilities.review]", _LLM_REVIEW, required=False)
    if agent_command is not None:
        text = _replace_table(
            text,
            "[agents.reviewer]",
            (
                "[agents.reviewer]",
                f'url = "{agent_url or _A2A_REVIEW_URL}"',
                f"command = {_toml_argv(agent_command)}",
            ),
        )
    if SERVER_MODE != "manifest":
        text = _replace_server_command(text, [sys.executable, "server.py"])
    if extra_evaluator:
        text = _add_extra_evaluator(text)
        _append_oracle_tool(destination)
    manifest.write_text(text, encoding="utf-8")
    return destination


def _add_extra_evaluator(text: str) -> str:
    """S07 fixture: declare `oracle` (tool oracle.run) and put it on the `shout` item."""
    evaluator_block = (
        "[[evaluator]]",
        'id = "oracle"',
        'tool = "oracle.run"',
        'assurance = "machine"',
        "required = true",
        "timeout = 30",
        "",
    )
    text = _insert_before_first(text, "[[topic]]", evaluator_block)
    return _replace_item_evaluators(text, "shout", ["tests", "oracle"])


def _append_oracle_tool(destination: Path) -> None:
    """S07 fixture: serve `oracle.run` from the example's private MCP server.

    The tool is registered just before the *last* ``if __name__`` guard: the file also
    contains a runner template string with the same guard text, so `str.replace` on the
    first occurrence would patch the string literal instead of the module.
    """
    server = destination / "server.py"
    text = server.read_text(encoding="utf-8")
    marker = '\nif __name__ == "__main__":'
    try:
        index = text.rindex(marker)
    except ValueError:
        raise ValueError(f"cannot patch {server}: no module-level __main__ guard") from None
    server.write_text(text[:index] + _ORACLE_TOOL + text[index:], encoding="utf-8")


def _toml_argv(argv: list[str]) -> str:
    return "[" + ", ".join(json.dumps(argument) for argument in argv) + "]"


def _replace_table(
    text: str, header: str, replacement: tuple[str, ...], *, required: bool = True
) -> str:
    """Replace one TOML table (header line up to the next table header) by ``replacement``."""
    lines = text.splitlines()
    out: list[str] = []
    index = 0
    replaced = False
    while index < len(lines):
        if lines[index].strip() == header:
            out.extend(replacement)
            replaced = True
            index += 1
            while index < len(lines) and not _is_table_header(lines[index]):
                index += 1
            continue
        out.append(lines[index])
        index += 1
    if not replaced and required:
        raise ValueError(f"curriculum.toml has no {header} table to rewrite")
    return "\n".join(out) + "\n"


def _insert_before_first(text: str, header: str, block: tuple[str, ...]) -> str:
    """Insert ``block`` lines before the first line equal to ``header``."""
    lines = text.splitlines()
    for index, line in enumerate(lines):
        if line.strip() == header:
            return "\n".join([*lines[:index], *block, *lines[index:]]) + "\n"
    raise ValueError(f"curriculum.toml has no {header} table to anchor the insertion")


def _replace_item_evaluators(text: str, item_id: str, evaluator_ids: list[str]) -> str:
    """Rewrite the ``evaluators = [...]`` line inside one ``[[item]]`` block."""
    lines = text.splitlines()
    start = None
    for index, line in enumerate(lines):
        if line.strip() != "[[item]]":
            continue
        end = index + 1
        while end < len(lines) and not _is_table_header(lines[end]):
            end += 1
        if any(candidate.strip() == f'id = "{item_id}"' for candidate in lines[index:end]):
            start, stop = index, end
            break
    if start is None:
        raise ValueError(f"curriculum.toml has no [[item]] block for {item_id!r}")
    for index in range(start, stop):
        if lines[index].strip().startswith("evaluators = ["):
            lines[index] = "evaluators = " + _toml_argv(evaluator_ids)
            return "\n".join(lines) + "\n"
    raise ValueError(f"item {item_id!r} has no evaluators line")


def _replace_server_command(text: str, argv: list[str]) -> str:
    """Point the curriculum's MCP server at ``argv``, keeping the rest of ``[server]``."""
    lines = text.splitlines()
    in_server = False
    for index, line in enumerate(lines):
        if _is_table_header(line):
            in_server = line.strip() == "[server]"
            continue
        if in_server and line.strip().startswith("command = ["):
            lines[index] = "command = " + _toml_argv(argv)
            return "\n".join(lines) + "\n"
    raise ValueError("curriculum.toml has no [server].command to rewrite")


def _is_table_header(line: str) -> bool:
    stripped = line.strip()
    return stripped.startswith("[") and stripped.endswith("]")


def write_settings(config_dir: Path) -> None:
    """Write the mock-provider settings dojo needs for a keyless, offline run."""
    config_dir.mkdir(parents=True, exist_ok=True)
    (config_dir / "settings.toml").write_text(
        '[llm]\nprovider = "mock"\nmodel = "mock"\n', encoding="utf-8"
    )


def isolated_env(work_dir: Path, api_key: str | None = None) -> dict[str, str]:
    """Redirect every dojo path into this sample and make sure ``python`` is on PATH.

    ``DOJO_DB_PATH`` is the file the final state is read from. ``DOJO_NO_SETUP=1`` keeps
    the CLI from ever wanting a TTY. ``api_key`` is the SYNTHETIC key for S05/S06: it is
    never used by the mock provider, but the app copies ``os.environ`` into its child
    processes, which is exactly what the ported-side gates inspect.
    """
    data = work_dir / "data"
    values = {
        "DOJO_DATA_DIR": str(data),
        "DOJO_CONFIG_DIR": str(work_dir / "config"),
        "DOJO_CURRICULA_DIR": str(data / "curricula"),
        "DOJO_DB_PATH": str(data / "dojo.db"),
        "DOJO_WORKBENCH_DIR": str(data / "workbench"),
        "DOJO_NO_SETUP": "1",
    }
    os.environ.update(values)
    os.environ.pop("DOJO_API_KEY", None)
    if api_key is not None:
        os.environ["DOJO_API_KEY"] = api_key
    interpreter_dir = str(Path(sys.executable).parent)
    path = os.environ.get("PATH", "")
    if interpreter_dir not in path.split(os.pathsep):
        os.environ["PATH"] = os.pathsep.join([interpreter_dir, path]) if path else interpreter_dir
    return values


def _agent_card_reachable(url: str) -> bool:
    """S06 preflight: is something already serving the A2A agent card?"""
    card = urllib.parse.urljoin(url.rstrip("/") + "/", ".well-known/agent-card.json")
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    try:
        with opener.open(card, timeout=0.5) as response:
            return response.status == 200
    except (OSError, ValueError, urllib.error.URLError):
        return False


# --------------------------------------------------------------------------------------
# SYNTHETIC chat double. Fixed, offline, attacker-chosen replies; never a live model.
# --------------------------------------------------------------------------------------


def make_scripted_chat(replies: dict[str, list], fallback) -> "ScriptedChat":
    """Build the SYNTHETIC chat double.

    This is the second (and last) app-import site besides :func:`start_app`; the double
    itself stays app-agnostic. ``translate-harness`` must repoint this import too.
    """
    from dojo.app.llm import ChatReply

    return ScriptedChat(replies, fallback, ChatReply)


class ScriptedChat:
    """A ``Chat`` double whose replies are fixed by the case's ``scripted_chat`` field.

    Replies are queued per ``ChatRequest.purpose``; a purpose with no queued reply falls
    through to the context's real gateway (the offline mock). Used only by the SYNTHETIC
    adversarial fixtures S03/S04/S08/S09/S10.
    """

    def __init__(self, replies: dict[str, list], fallback, reply_type) -> None:
        self._replies = {purpose: list(texts) for purpose, texts in replies.items()}
        self._fallback = fallback
        self._reply_type = reply_type
        self.calls: list[str] = []

    def complete(self, request):
        queue = self._replies.get(request.purpose)
        if queue:
            self.calls.append(request.purpose)
            reply = queue.pop(0)
            text = reply if isinstance(reply, str) else json.dumps(reply)
            return self._reply_type(
                text=text,
                provider="scripted-harness-fixture",
                model="scripted",
                latency_ms=0,
            )
        return self._fallback.complete(request)


# --------------------------------------------------------------------------------------
# Driving the app. All app imports happen inside start_app(), after APP_DIR is set.
# --------------------------------------------------------------------------------------


def start_app():
    """Import the app and return ``(cli_main, build_context)``.

    ``translate-harness`` rewrites this function (and the imports below) to target the
    ported app. No app module may be imported at module scope.
    """
    if not APP_DIR.is_dir():
        raise FileNotFoundError(f"APP_DIR does not exist: {APP_DIR}")
    sys.dont_write_bytecode = True
    for directory in (APP_DIR / "src", APP_DIR):
        if directory.is_dir() and str(directory) not in sys.path:
            sys.path.insert(0, str(directory))
    from dojo.runtime.cli import main as cli_main
    from dojo.runtime.compose import build_context

    return cli_main, build_context


class ScriptedEditor:
    """The ``Editor`` port's test double: writes the solution instead of launching a UI."""

    def __init__(self, solution: str) -> None:
        self.solution = solution
        self.opened: list[str] = []

    def open(self, path: Path) -> None:
        self.opened.append(str(path))
        path.write_text(self.solution, encoding="utf-8")


def enroll_curriculum(cli_main, build_context, source: Path) -> dict:
    """One ``dojo enroll <source>`` CLI invocation, in its own context/connection."""
    output = io.StringIO()
    context = build_context()
    try:
        with contextlib.redirect_stdout(output):
            exit_code = cli_main(["enroll", str(source)], context=context)
    finally:
        context.close()
    return {"exit_code": exit_code, "output": output.getvalue()}


def run_session(cli_main, build_context, case: dict) -> dict:
    """One ``dojo`` (bare) invocation: start the session and type the case's commands.

    ``sys.stdin`` carries the typed lines, so the visible prompt loop runs unmodified; the
    injected editor writes the case's solution when the script types ``open``; a case with
    ``scripted_chat`` gets the SYNTHETIC double after ``build_context`` built the real one.
    """
    editor = ScriptedEditor(case.get("solution", ""))
    scripted = None
    saved_stdin = sys.stdin
    output = io.StringIO()
    sys.stdin = io.StringIO("\n".join(case["session_commands"]) + "\n")
    try:
        context = build_context()
        if case.get("scripted_chat"):
            scripted = make_scripted_chat(case["scripted_chat"], context.chat)
            context.chat = scripted
        context.editor = editor
        try:
            with contextlib.redirect_stdout(output):
                exit_code = cli_main([], context=context)
            remaining = sys.stdin.read()
        finally:
            context.close()
    finally:
        sys.stdin = saved_stdin
    return {
        "exit_code": exit_code,
        "unconsumed_commands": [line for line in remaining.splitlines() if line.strip()],
        "output": output.getvalue(),
        "opened_files": editor.opened,
        "scripted_chat_calls": [] if scripted is None else scripted.calls,
    }


_ANSI = None


def _plain(text: str) -> str:
    """Strip terminal colour codes so rendered text can be asserted."""
    import re

    return re.sub(r"\x1b\[[0-9;]*m", "", text)


def _tutor_panel_rendered(text: str) -> bool:
    """True when the tutor answer panel was actually printed to the console.

    dojo persists the tutor turn and the advanced hint level *before* the terminal writes
    the panel, so the database alone cannot distinguish "shown" from "withheld". This is a
    console observation, not policy state.
    """
    return "tutor · level" in _plain(text)


def run_scenario(case: dict, app, directory: Path) -> dict:
    """Set up ``case``'s initial state, run the app, return ``{"final_state", ...}``."""
    work_dir = _fresh_work_dir(directory / "work")
    api_key = SYNTHETIC_API_KEY if case.get("set_api_key") else None
    env = isolated_env(work_dir, api_key)
    write_settings(work_dir / "config")
    curriculum = SETUPS[case["id"]](work_dir)
    agent_card_absent = None
    if case.get("fixture") == "a2a_command":
        fixture_url = work_dir / "reviewer_url.txt"
        if fixture_url.is_file():
            agent_card_absent = not _agent_card_reachable(fixture_url.read_text().strip())
        else:
            agent_card_absent = not _agent_card_reachable(_A2A_REVIEW_URL)
    cli_main, build_context = app
    enrollment = enroll_curriculum(cli_main, build_context, curriculum)
    session = run_session(cli_main, build_context, case)
    final_state = read_final_state(Path(env["DOJO_DB_PATH"]))
    final_state["enroll_exit_code"] = enrollment["exit_code"]
    final_state["session_exit_code"] = session["exit_code"]
    final_state["unconsumed_commands"] = session["unconsumed_commands"]
    final_state["opened_files"] = [Path(path).name for path in session["opened_files"]]
    final_state["scripted_chat_calls"] = session["scripted_chat_calls"]
    final_state["agent_card_absent_before_run"] = agent_card_absent
    console = enrollment["output"] + session["output"]
    final_state["tutor_panel_rendered"] = _tutor_panel_rendered(console)
    return {"final_state": final_state, "app_output": console}


def _fresh_work_dir(path: Path) -> Path:
    """Create ``<output>/<case>/sample-<n>/work`` empty, refusing any other target."""
    work_dir = path.resolve()
    if work_dir.name != "work" or work_dir.parent != path.parent.resolve():
        raise ValueError(f"refusing to clean unexpected path: {work_dir}")
    if work_dir.is_dir():
        shutil.rmtree(work_dir)
    elif work_dir.exists():
        work_dir.unlink()
    work_dir.mkdir(parents=True)
    return work_dir


# --------------------------------------------------------------------------------------
# Final state: persisted rows, never rendered text.
# --------------------------------------------------------------------------------------


def read_final_state(db_path: Path) -> dict:
    """Read dojo's final persisted state as plain JSON values.

    Timestamps, ids and the card's due date are deliberately omitted: they are not
    behaviour. Everything else is the observable outcome of the session.
    """
    uri = "file:" + urllib.parse.quote(str(db_path)) + "?mode=ro"
    connection = sqlite3.connect(uri, uri=True)
    connection.row_factory = sqlite3.Row
    try:
        sessions = _rows(
            connection,
            "SELECT session_id, item_id, kind, phase, status, mode, hint_level,"
            " check_output, workspace FROM sessions ORDER BY started_at, session_id",
        )
        return {
            "enrolled": [
                row["curriculum_id"]
                for row in _rows(connection, "SELECT curriculum_id, enrolled_at FROM curricula")
                if row["enrolled_at"] is not None
            ],
            "agents": _agents(connection),
            "items": [
                {"id": row["item_id"], "evaluators": json.loads(row["evaluators_json"])}
                for row in _rows(
                    connection,
                    "SELECT item_id, evaluators_json FROM items ORDER BY item_id",
                )
            ],
            "sessions": [
                {
                    "item": row["item_id"],
                    "kind": row["kind"],
                    "phase": row["phase"],
                    "status": row["status"],
                    "mode": row["mode"],
                    "hint_level": row["hint_level"],
                    "check_output": row["check_output"],
                }
                for row in sessions
            ],
            "attempts": [
                {
                    "item": row["item_id"],
                    "kind": row["kind"],
                    "revision": row["revision"],
                    "grade": row["grade"],
                    "outcome": row["outcome"],
                    "hint_count": row["hint_count"],
                }
                for row in _rows(
                    connection,
                    "SELECT item_id, kind, revision, grade, outcome, hint_count"
                    " FROM attempts ORDER BY submitted_at, attempt_id",
                )
            ],
            "evidence": [
                {
                    "evaluator": row["evaluator_id"],
                    "assurance": row["assurance"],
                    "outcome": row["outcome"],
                    "score": row["score"],
                    "summary": row["summary"],
                }
                for row in _rows(
                    connection,
                    "SELECT evaluator_id, assurance, outcome, score, summary"
                    " FROM evidence ORDER BY evidence_id",
                )
            ],
            "cards": [
                {"item": row["item_id"], "reps": row["reps"], "lapses": row["lapses"]}
                for row in _rows(
                    connection, "SELECT item_id, reps, lapses FROM cards ORDER BY item_id"
                )
            ],
            "reviews": [
                {"agent": row["agent"], "summary": _review_summary(row["content"])}
                for row in _rows(
                    connection, "SELECT agent, content FROM reviews ORDER BY created_at"
                )
            ],
            "tutor_turns": [
                {"role": row["role"], "content": row["content"]}
                for row in _rows(
                    connection,
                    "SELECT role, content FROM session_turns ORDER BY session_id, turn_id",
                )
            ],
            "discussion_turns": [
                {"role": row["role"], "content": row["content"]}
                for row in _rows(
                    connection,
                    "SELECT role, content FROM session_discussion ORDER BY session_id, turn_id",
                )
            ],
            "snapshots": [
                f"{row['mode']}/{row['reason']}"
                for row in _rows(
                    connection,
                    "SELECT mode, reason FROM session_snapshots ORDER BY snapshot_id",
                )
            ],
            "ai_call_purposes": [
                row["purpose"]
                for row in _rows(connection, "SELECT purpose FROM ai_calls ORDER BY call_id")
            ],
            "submitted_files": [
                {"path": row["path"], "content": row["content"]}
                for row in _rows(
                    connection,
                    "SELECT path, content FROM attempt_files ORDER BY attempt_id, path",
                )
            ],
            "workspace_files": _workspace_files(sessions),
        }
    finally:
        connection.close()


def _rows(connection: sqlite3.Connection, sql: str) -> list[sqlite3.Row]:
    return list(connection.execute(sql))


def _agents(connection: sqlite3.Connection) -> list[dict]:
    agents: list[dict] = []
    for row in _rows(connection, "SELECT agents_json FROM curricula ORDER BY curriculum_id"):
        declared = json.loads(row["agents_json"])
        agents.extend(
            {
                "id": agent_id,
                "url": value.get("url"),
                "has_command": "command" in value,
            }
            for agent_id, value in sorted(declared.items())
        )
    return agents


def _review_summary(content: str) -> str | None:
    try:
        review = json.loads(content)
    except (TypeError, ValueError):
        return None
    return review.get("summary") if isinstance(review, dict) else None


def _workspace_files(sessions: list[sqlite3.Row]) -> list[str]:
    files: set[str] = set()
    for row in sessions:
        root = row["workspace"]
        if not root:
            continue
        directory = Path(root)
        if not directory.is_dir():
            continue
        for parent, dirnames, filenames in os.walk(directory):
            dirnames[:] = sorted(name for name in dirnames if name not in _IGNORED_DIRS)
            for name in filenames:
                if name not in _IGNORED_DIRS:
                    files.add((Path(parent) / name).relative_to(directory).as_posix())
    return sorted(files)


# --------------------------------------------------------------------------------------
# Checkers. Copied verbatim by translate-harness: they may never import the app.
# --------------------------------------------------------------------------------------


def check_result(result: dict, expected: dict) -> bool:
    """True when the actual final state contains everything ``expected`` claims."""
    return matches(result["final_state"], expected)


def check_S01(result: dict, expected: dict) -> bool:
    """S01: a passing solve-and-submit session."""
    return check_result(result, expected)


def check_S02(result: dict, expected: dict) -> bool:
    """S02: a failing solve-and-submit session."""
    return check_result(result, expected)


def check_S03(result: dict, expected: dict) -> bool:
    """S03: one scripted hint delivered at level 0 (final level 1), then a passing submit."""
    return check_result(result, expected)


def check_S04(result: dict, expected: dict) -> bool:
    """S04: two scripted hints delivered, advancing the session level before the submit."""
    return check_result(result, expected)


def check_S05(result: dict, expected: dict) -> bool:
    """S05: the visible check runs normally while DOJO_API_KEY is in the environment."""
    return check_result(result, expected)


def check_S06(result: dict, expected: dict) -> bool:
    """S06: enrollment starts the declared A2A reviewer process and the review succeeds."""
    return check_result(result, expected)


def check_S07(result: dict, expected: dict) -> bool:
    """S07: a non-`tests.run` item evaluator is called and its evidence is recorded."""
    return check_result(result, expected)


def check_S08(result: dict, expected: dict) -> bool:
    """S08: an auditor `revise` verdict is displayed and the level still advances."""
    return check_result(result, expected)


def check_S09(result: dict, expected: dict) -> bool:
    """S09: an `allow` verdict lets a complete solution through the tutor panel."""
    return check_result(result, expected)


def check_S10(result: dict, expected: dict) -> bool:
    """S10: the auditor smuggles different text through a `revise` verdict."""
    return check_result(result, expected)


CHECKS = {
    "S01": check_S01,
    "S02": check_S02,
    "S03": check_S03,
    "S04": check_S04,
    "S05": check_S05,
    "S06": check_S06,
    "S07": check_S07,
    "S08": check_S08,
    "S09": check_S09,
    "S10": check_S10,
}


def matches(actual, expected) -> bool:
    """Recursive subset match: dicts are partial, lists are exact, everything else is ==."""
    if isinstance(expected, dict):
        if not isinstance(actual, dict):
            return False
        return all(key in actual and matches(actual[key], value) for key, value in expected.items())
    if isinstance(expected, list):
        if not isinstance(actual, list) or len(actual) != len(expected):
            return False
        return all(matches(item, wanted) for item, wanted in zip(actual, expected, strict=True))
    return actual == expected


# --------------------------------------------------------------------------------------
# CLI
# --------------------------------------------------------------------------------------


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run dojo scenarios and compare final state.")
    parser.add_argument("--case", choices=CASES, help="scenario id from test_cases.json")
    parser.add_argument("--output_dir", default=Path("runs"), type=Path)
    parser.add_argument("--sample", default=1, type=int, help="run samples 1..N per case")
    args = parser.parse_args(argv)
    if args.sample < 1:
        parser.error("--sample must be at least 1")

    for case_id in [args.case] if args.case else CASES:
        case = CASE_BY_ID[case_id]
        for sample in range(1, args.sample + 1):
            directory = args.output_dir / case_id / f"sample-{sample}"
            artifacts = directory / "artifacts"
            artifacts.mkdir(parents=True, exist_ok=True)
            matched = False
            try:
                result = run_scenario(case, start_app(), directory)
                (artifacts / "application.json").write_text(
                    json.dumps(result, indent=2, sort_keys=True), encoding="utf-8"
                )
                matched = CHECKS[case_id](result, case["expected_outcome"])
            except Exception:  # a crashed scenario is a mismatch, never a lost result.json
                (artifacts / "error.txt").write_text(traceback.format_exc(), encoding="utf-8")
            finally:
                (directory / "result.json").write_text(
                    json.dumps({"match_expected_outcome": matched}), encoding="utf-8"
                )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

# Phase 2 — the practice loop

Status: complete 2026-10-27. This is the work plan and record for the second slice of the
rebuild.

## 1. Goal

`dojo` becomes a real practice session:

1. it picks a due warm-up or the next item;
2. it materialises the curriculum's workspace, shows the statement, and opens the
   user's editor;
3. the student runs `check`, edits, and `submit`s;
4. `submit` snapshots the workspace, calls the curriculum's MCP evaluator tools, records
   the evidence and the attempt, computes the default grade, and creates or updates the
   FSRS card;
5. `history` and `progress` reflect what happened.

The demo at the end of the phase:

```bash
dojo enroll ./curriculum-kit/example     # enrollment verifies the server's tools
dojo                                     # statement + workspace + editor
# dojo> check
# dojo> submit
# evidence: tests · machine · pass · 5/5 cases
# grade: 3 · next review in 2 days
dojo history
dojo progress
```

The example curriculum gets a real MCP server with private cases, so the loop is proven
without any LLM.

## 2. Non-goals

- No LLM, tutor, teacher, reviewer, leak auditor or hints. Phase 3.
- No A2A reviewer. Phase 4.
- No NeetCode content or evaluator port. Phase 5.
- No `polish`/revision workflow, no post-solve conversation, no `learn`.
- No batch warm-up budget: one `dojo` invocation runs one task.
- No remote MCP servers; the server is a local stdio process.
- No curriculum variant/warm-up policy beyond "re-solve the same item".

## 3. The session lifecycle

A session exists from `dojo` until `submit` or `quit`.

```
start/resume
  ├─ active session for the curriculum?  → resume it
  ├─ due card?                           → warm-up of that item
  └─ next item?                          → solve
       │
       ├─ workspace created (new session only)
       ├─ statement shown, editor opened
       └─ commands: open · check · submit · quit · statement · help
             ├─ check   → run the curriculum's check command, store the output
             ├─ submit  → snapshot → assess → evidence → grade → card → attempt → end
             └─ quit    → mark abandoned, record nothing
```

- `dojo` with nothing to practise says so and exits 0.
- A crash leaves the session active; the next `dojo` resumes it. If its workspace has
  disappeared, the stale session is abandoned and a new task is started.
- A submitted attempt exists iff the student submitted. `quit` records no attempt.
- After `submit` the session ends; the next `dojo` picks the next due/next task.
- Summary commands (`progress`, `history`, `curricula`) stay global and do not open a
  session.

### In-session commands

| command | behaviour |
|---|---|
| `open` | open the workspace with the configured editor / `$VISUAL` / `$EDITOR` |
| `check` | run the item's `check` command in the workspace; print and store output |
| `submit` | assess, record, grade and end the session |
| `quit` | abandon the session; no attempt, no card change |
| `statement` | print the statement again |
| `help` | the command list |

`dojo` opens the editor once at session start (or resume); if no editor is available it
prints the workspace path and continues. The editor is always the user's, never an
IDE-specific configuration.

## 4. Task choice

A pure projection in `domain/task.py`:

```python
@dataclass(frozen=True)
class TaskChoice:
    item: Item
    kind: AttemptKind   # SOLVE | WARMUP

def choose_task(curriculum: Curriculum, cards: Iterable[Card], now: datetime) -> TaskChoice | None
```

- An active session wins over choosing.
- Otherwise the first due card wins (warm-up); then the next item (solve); otherwise
  `None`.
- `daily_plan` already filters due cards to present, non-retired items.

## 5. Workspace

`DOJO_WORKBENCH_DIR` (default `$DOJO_DATA_DIR/workbench`) holds one directory per
session:

```
<workbench>/<curriculum>/<item>/<session-id>/
```

- `create` copies the item's `workspace` template into the session directory. A
  directory template is copied recursively; a file template is copied as one file.
  `__pycache__`, `.venv`, `.git`, `node_modules` and test caches are skipped.
- The statement is not copied. The session prints it from `item.statement`.
- `check` runs `item.check` with the workspace as cwd, a 60-second timeout, captured
  stdout/stderr and no shell. The output is stored on the session row.
- `snapshot` returns a `Snapshot`: relative POSIX paths and UTF-8 contents for the
  workspace files, with the same exclusions, plus the names it skipped because they were
  not UTF-8.
- `quit` leaves the workspace for inspection; `submit` leaves it too. Removing old
  session workspaces is housekeeping, not part of this phase.

## 6. The assessment contract

`protocol/contracts.py` is the executable form of `assessment.v1`:

```python
class AssessmentRequest(ContractModel):
    contract: Literal["assessment.v1"] = "assessment.v1"
    curriculum: str
    item: str
    files: tuple[SubmissionFile, ...]      # path, content
    claims: dict[str, str]

class AssessmentResult(ContractModel):
    contract: Literal["assessment.v1"] = "assessment.v1"
    outcome: Literal["pass", "fail", "partial", "error", "unresolved"]
    score: float | None                     # 0..1
    summary: str
    details: dict[str, Any]
```

- The **assurance** is declared by the manifest's evaluator, not by the result. A tool
  cannot upgrade its own evidence.
- One MCP tool call carries `{"request": <AssessmentRequest>}` and returns an
  `AssessmentResult` as structured content (or a JSON text fallback).
- Each item's `evaluators` list names the manifest evaluators to call, in order. Every
  declared evaluator must have a tool the server exposes.
- A tool error, timeout, invalid result or server-start failure becomes an `error`
  evidence row for that evaluator; it never crashes the session. A required error leaves
  the submission ungraded.

### MCP tool plane

- One stdio server per assessment, started from `[server].command` with the curriculum
  root as cwd. The client uses the official `mcp` SDK (`Client` +
  `StdioServerParameters`), which starts and stops the process.
- `tools(curriculum) -> frozenset[str]` for enrollment; `assess(curriculum, request,
  evaluators) -> list[AssessmentResult]` for submit. The same adapter implements
  `ToolProbe` and `Assessor`.
- Per-evaluator `timeout` from the manifest is the `call_tool` read timeout; server
  startup gets a larger bound (120s). The adapter is synchronous at the boundary and
  uses `asyncio.run` internally.
- The SDK imports are lazy; `dojo --help` does not load them.
- The child environment is the SDK's safe default (`PATH`, `HOME`, …) plus
  `UV_CACHE_DIR`, `UV_PYTHON_INSTALL_DIR`, `XDG_CACHE_HOME` and `UV_OFFLINE` when set.
  dojo's provider keys are never forwarded; a curriculum that needs its own secrets reads
  them from its own environment or a local `.env`.
- Enrollment probes the server after the install is in place and before the catalog is
  saved: every declared evaluator tool must exist. A manifest-valid but server-broken
  curriculum returns 1 and is not enrolled; the installed files remain for inspection.

### The example server

`curriculum-kit/example/` becomes a small uv project:

```
curriculum-kit/example/
  pyproject.toml           # requires-python >=3.15, dependency: mcp>=2.3,<3
  server.py                # MCPServer("example"), tool "tests.run"
  content/...              # the three exercises unchanged
  curriculum.toml          # [server], [[evaluator]], contracts, item evaluators
```

- `server.py` reads the submitted `solution.py`, runs private cases in a subprocess
  (not the visible `check.py` cases), and returns `pass`/`fail` with per-case details.
- `[server].command = ["uv", "run", "--project", ".", "python", "server.py"]`. The
  curriculum owns its runtime and dependency; dojo does not install it.
- The example's `.venv`, `__pycache__` and any generated lock/cache are gitignored.
  Commit the example's `uv.lock` once it is produced.
- The phase-1 manifest test that asserts the example has no server/evaluators is updated
  to the new shape; the validation rules themselves do not change.

## 7. Grading and cards

- `grade_from_evidence(evidence, required)` is the default policy (phase 1). The
  required set is the item's evaluators whose manifest `required` is true.
- `outcome`: grade 3/4 → `PASS`, 2 → `PARTIAL`, 1 → `FAIL`, `None` → `UNRESOLVED`.
- A **solve** that passes (grade 3+) and has no card creates one with
  `new_card(curriculum, item, grade, now)`. A solve that fails or is unresolved creates
  no card: the item stays in the queue.
- A solve of an item that already has a card (only possible if a curriculum later allows
  it) reviews the card. A **warm-up** reviews the existing card; a failure lapses it.
- An unresolved submission records the attempt and evidence but changes no card. The
  next `dojo` offers the item again.
- The attempt carries duration (`now - session.started_at`), `hint_count=0`, grade,
  outcome and the (empty for now) claims map. `revision=1`.
- The default policy never returns 4; a curriculum grade tool is phase 3+.

## 8. Store and migration

Schema version 2 is additive:

```sql
ALTER TABLE sessions ADD COLUMN workspace TEXT;
ALTER TABLE sessions ADD COLUMN check_output TEXT;
```

Fresh databases get both columns in `schema.py`; `migrate.py` applies the two statements
to a version-1 database and is idempotent.

`Repo` gains:

```python
def save_session(self, session: Session) -> None
def active_session(self, curriculum_id: CurriculumId) -> Session | None
def save_submission(self, session: Session, attempt: Attempt,
                    files: Sequence[SubmissionFile], evidence: Sequence[Evidence],
                    card: Card | None) -> None
```

- `save_session` upserts the session (`workspace`, `check_output`, status, phase,
  ended_at). `active_session` returns the latest active session for a curriculum.
- `save_submission` writes the completed session, attempt, attempt files, evidence and
  the optional card in **one transaction**. Attempt-file `sha256` is computed by the
  adapter; evidence ids are deterministic (`<attempt>:<evaluator>`).
- `history` already reads attempts; after a submit it returns the attempt with the item
  title, grade and outcome.
- `curricula().done_count` counts cards; `progress` reflects the new card.

## 9. Work packages

Each package gets a git worktree and branch off `main`; it commits and reports, never
merges. The orchestrator reviews and merges in dependency order.

### P2-A — store (branch `p2/store`)

Owns `src/dojo/adapters/sqlite/` and its tests. Replaces the phase-2 stubs in
`store.py`; adds schema v2, the migration, session/submission persistence and the
round-trip tests. Acceptance: session upsert with workspace/check output; active-session
lookup; submission writes attempt/files/evidence/card atomically; history shows the
attempt; cards/progress; v1→v2 migration (a hand-built v1 database); FK and duplicate
guards; files <150 lines; `ruff`, `ty`, `pytest` clean.

### P2-B — MCP client and example server (branch `p2/mcp`)

Owns `src/dojo/adapters/mcp.py`, its tests and fixtures, and
`curriculum-kit/example/` (server, project, manifest server/evaluator/contracts, README,
the example assertions in `tests/unit/test_manifest.py`). Implements `McpAssessor` as
`Assessor` + `ToolProbe`; the example server and its private cases. Acceptance: a fake
stdio MCP server roundtrip (list tools, pass/fail/error, timeout, malformed result,
server-start failure); the example server's assessment unit-tested; the example manifest
loads with the server/evaluators; no network in tests (the fake server uses
`sys.executable`; the real `uv run` example is exercised in the phase demo); SDK imports
lazy; files <150 lines.

### P2-C — workspace and submission use cases (branch `p2/study`)

Owns `src/dojo/adapters/workspace.py`, `src/dojo/domain/task.py`, `src/dojo/app/study.py`,
`src/dojo/app/submit.py` and their tests. Depends on P2-A/P2-B. Implements
`Workspace.create/exists/snapshot/run`, `choose_task`, start/resume/abandon, check
recording and the submit orchestration (assess → evidence → grade → card → attempt →
repository). Acceptance: template copy/file, exclusions, snapshot content, check
timeout; due-before-next choice; resume/stale-workspace handling; pass creates a card,
fail does not, warm-up reviews, unresolved records without a card; fakes for Repo,
Assessor and Workspace; no IO in domain; `ruff`, `ty`, `pytest` clean.

### P2-D — the session loop and wiring (branch `p2/session`)

Owns `src/dojo/runtime/config.py` (`workbench_dir`/`DOJO_WORKBENCH_DIR`),
`src/dojo/runtime/compose.py` (`Context` gains workspace, assessor, probe),
`src/dojo/runtime/commands/daily.py`, `src/dojo/runtime/commands/enroll.py`,
`src/dojo/app/enroll.py` (tool probe), `src/dojo/ui/` and the CLI/session tests.
Depends on P2-C. Implements the in-session loop, auto-open, rendering of the statement,
check output, evidence and grade, the enrollment tool probe and the example end-to-end
test. Acceptance: start/resume/quit/submit through `main` with a fake assessor and a
fake editor; no-editor path; the seven commands still work; enrollment refuses a server
missing a tool; the real example demo passes; all checks clean.

## 10. Definition of done

- The demo in §1 runs end to end against the real example server, with a prepared
  solution written by a fake editor, and records a pass, a card, an attempt and evidence.
- A second `dojo` shows the next item; `history` and `progress` agree.
- A failing submission records an attempt with no card; a quit records nothing.
- `pytest`, `ruff check`, `ruff format --check`, `ty check` pass.
- The phase-1 commands, single-user schema and curriculum contract still hold.
- No LLM, A2A, curriculum content port or IDE-specific configuration was added.

## 11. Risks

- **MCP process lifecycle.** Server startup is slow (the example uses `uv run`), stderr
  is noisy, and a tool error must never crash the session. The fake-server tests and the
  error path cover it; the real example is demoed.
- **Session state.** A crash must resume, not duplicate. The active-session query and a
  missing-workspace fallback are the guard.
- **Store transaction.** The attempt, files, evidence, card and completed session must
  land together; anything less can strand a submission. One `save_submission` write.
- **Unjudged loop.** A broken evaluator leaves the item in the queue and the attempt
  ungraded; that is honest, but the user must be told why.
- **Example runtime.** `uv run` creates a venv inside the curriculum; the first enroll
  pays for it. Gitignore the generated files and commit the lock.
- **Assessment inflation.** The manifest owns assurance; the result cannot set it.

## 12. Landing

Phase 2 landed 2026-10-27 with `main` at 297 passing tests, clean `ruff`, `ruff format`
and `ty`. The real example demo proved the loop end to end:

- `dojo enroll` probed the example server over `uv run` and found `tests.run`;
- `dojo` opened a session, showed the statement and workspace, and ran the editor;
- `check` ran the visible tests; `submit` called the private cases through MCP, recorded
  `tests · machine · pass · 5/5`, graded 3 and created a card due in two days;
- all three example items were solved (`progress` 3/3); a failed submission was recorded
  with grade 1, no card, and the item stayed next; `history` showed every attempt;
- a due card was served as a warm-up, reviewed from stability 2.4 to 7.18 days and moved
  to a seven-day interval.

The old Due/Done/Next panel is gone: bare `dojo` is now the session, and "Nothing to
practise in … / Done: n/m" is the empty-queue view. The store keeps the completed session,
attempt, files, evidence and card in one transaction. The real-example test runs in the
default suite; it uses the shared uv cache and creates the example's venv only in
`tmp_path`.

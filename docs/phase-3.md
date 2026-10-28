# Phase 3 — the LLM agents

Status: complete 2026-10-27. This is the work plan and record for the third slice of the
rebuild.

## 1. Goal

The practice loop gets its agents:

- **tutor** (in-solve): any non-command question is answered at the current hint level,
  then leak-audited. A response that leaks or cannot be audited is withheld.
- **teacher** (learn): `learn` hands the topic to a teacher that never sees the item
  statement; `practice` comes back to a fresh session.
- **reviewer** (post-solve): after a submission is recorded, a structured critique is
  produced and stored. It is advisory and never changes the grade.
- **auditor** (guard): the tutor answer is checked against the curriculum's hint policy
  before it is shown.

The model gateway owns providers, keys, budgets and provenance. The curriculum owns the
prompts and hint policy; the engine supplies a generic default when they are absent.

Demo at the end of the phase, with `[llm].provider = "mock"`:

```text
dojo> why does a set help here?
tutor · level 1
[audited answer rendered as Markdown]

dojo> learn
learn> what is a hash table?
teacher · [topic primer, no item statement]
learn> practice
[returns to a fresh session]

dojo> check
dojo> submit
[assessment + grade + card]
review · [strengths, improvements, next steps]
```

A real provider works through the same path when its key is in the environment; the mock
exists so the flow and the tests never need a network or a key.

## 2. Non-goals

- No A2A agents; the capability resolver treats `a2a` as not yet available. Phase 4.
- No NeetCode prompts or curriculum port. Phase 5.
- No post-solve conversation, `polish`, revisions or a second review pass.
- No streaming, token-cost UI, model picker or `dojo setup` provider wizard.
- No live provider tests. A gateway test uses an `httpx.MockTransport`; the session tests
  use a scripted `Chat` double; the demo uses `provider = "mock"`.
- No persisted teacher transcript: the teacher conversation lives for the `learn` loop.
  Tutor turns and AI provenance are persisted.

## 3. Capabilities and assets

The manifest already declares `[capabilities.*]`. Phase 3 uses:

| manifest key | purpose | default when absent |
|---|---|---|
| `assist` | tutor | generic Socratic tutor, default hint policy |
| `instruct` | teacher | generic topic teacher |
| `review` | reviewer | generic structured reviewer |
| `audit` | leak auditor | generic strict auditor |

```toml
[capabilities.assist]
impl = "llm"                 # llm | default; mcp/a2a are phase 4
prompt = "prompts/tutor.md"  # must exist
model = "tutor"              # a key in settings [models]
hint_policy = "policies/hints.toml"

[capabilities.instruct]
impl = "llm"
prompt = "prompts/teacher.md"
model = "teacher"

[capabilities.review]
impl = "llm"
prompt = "prompts/reviewer.md"
model = "reviewer"

[capabilities.audit]
impl = "llm"
prompt = "prompts/leak.md"
model = "auditor"
```

- `model` is a **key**, resolved as `settings.models[key]` then `settings.model`. A
  curriculum never names a concrete vendor model.
- The prompt file is the system prompt. The engine appends a structured context message;
  the curriculum does not template engine internals.
- The loader must also validate `hint_policy` exists and parses (today it validates only
  the prompt path).
- `impl = "mcp"` or `"a2a"` is accepted by the loader but the phase-3 resolver reports
  "not available in this phase"; the capability degrades rather than crashing.

## 4. Hint policy

`policies/hints.toml` is curriculum-owned:

```toml
reset_markers = ["stuck", "no idea", "i don't know"]

[[level]]
name = "articulate"
may = "Ask what they have tried and where exactly they are stuck."

[[level]]
name = "conceptual nudge"
may = "Name a property or invariant; do not name a technique or write code."

# ... more levels, least revealing first
```

- Levels are ordered from least to most revealing. The session starts at 0.
- A student message containing a reset marker uses level 0 for that answer.
- A **delivered** answer advances to `min(level + 1, last)`. A withheld answer does not
  advance.
- The tutor system prompt receives the level name and `may` text; the auditor receives
  the same policy text plus the candidate.
- The engine has a generic three-level default; the example supplies its own.
- The policy parser is strict: at least one level, non-empty names/`may`, reset markers
  are non-empty strings. A malformed policy is an enrollment error.

## 5. Leak audit — fail closed

The auditor is the guard on the one guarantee dojo cannot deliver on trust.

- Input: the candidate answer, the current level name/`may`, the statement, and the
  student's current files. **No evidence, no reference solution, no hidden tests.**
- Output (`AuditResult`): `verdict` (`allow` | `revise` | `block`), `reason`, optional
  `revised`.
- `allow` shows the candidate; `revise` shows the auditor's rewrite; `block` withholds.
- A model error, a timeout, an unreadable result or a malformed verdict **withholds the
  answer**, does not advance the level, and says the leak check failed. It never shows an
  unaudited answer.
- One JSON retry is allowed for a transient hiccup; a second failure is a failure.
- The auditor is a cheap role: temperature 0, small output cap, interactive timeout.

## 6. The model gateway

`app/llm.py` is the port; `adapters/llm/` is the implementation.

```python
ChatRequest(purpose, model, messages, json, temperature, max_tokens, timeout)
ChatReply(text, provider, model, latency_ms, prompt_tokens, completion_tokens)
ChatError(message, network: bool, status: int | None)
Chat.complete(request) -> ChatReply
```

- Providers: **DeepSeek** and **OpenAI** (OpenAI-compatible chat completions) and
  **Anthropic** (messages API, forced `emit_json` tool for JSON), plus **mock**.
- Keys come from `DEEPSEEK_API_KEY` / `OPENAI_API_KEY` / `ANTHROPIC_API_KEY`; a missing
  key is a `ChatError` with a clear message, not a crash.
- `[llm].provider`, `[llm].model`, optional `[llm].base_url`, and `[models]` role keys.
  `dojo settings` writes the template; the base URL is for local OpenAI-compatible
  servers.
- Budgets by purpose: tutor interactive (60s, ~1024 tokens), teacher long (180s, ~2048),
  reviewer long/JSON (180s, ~4096), auditor interactive/JSON (60s, ~256). Temperature 0
  for reviewer/auditor.
- One retry for a network/5xx failure; no retry for 401/429 or a malformed response.
- The vendor adapter uses `httpx` directly, with `lazy` imports. A test provider transport
  is injected for unit tests; no live network.
- Every successful call returns provenance; the app records an `AiCall` with purpose,
  provider, model, prompt SHA-256, latency, token counts and session id. AI provenance is
  not evidence.
- The **mock** provider is deterministic per purpose: a harmless tutor hint, an `allow`
  audit, a teacher primer and a well-formed reviewer JSON. It exists for offline demos
  and for a user without a key.

## 7. The agent runtime

`app/ai/` (or a small package of the same name) is pure context-building plus one gateway
call:

- `resolve_spec(curriculum, capability, settings) -> AgentSpec` reads the prompt file (or
  the default), the hint policy (assist only), and the model. A blocked/absent
  implementation returns a typed `AgentUnavailable`, never an exception from the session.
- `TutorView`: statement, student files, check output, prior turns, hint level. **No
  evidence.**
- `TeacherView`: curriculum title, topic title/summary, a compact learner summary, the
  conversation. **No item statement.**
- `ReviewerView`: statement, files, evidence, grade, claims. Post-solve only.
- `AuditView`: candidate, level name/`may`, statement, student files. **No reference.**
- The system prompt is the curriculum's file/default. The first user message is a labeled
  context block; prior turns follow as user/assistant messages.
- `tutor.ask(...) -> TutorResult(text, delivered, level, next_level, audit_failed, reason,
  tutor_reply, audit_reply)`: call the tutor, audit, decide. One JSON retry for the audit.
- `teacher.reply(...) -> TeacherReply(text, reply)`: no audit; no item statement.
- `reviewer.review(...) -> ReviewOutcome(result, reply)`: JSON parse of `ReviewResult`;
  invalid -> a typed failure, no review.
- `audit.audit(...) -> AuditOutcome(result, reply)`: internal to the tutor.
- Default prompts are subject-agnostic and say so: no solving, no hidden material, a
  structured reviewer JSON, an auditor JSON.
- The schemas `ReviewResult` (`summary`, `strengths`, `improvements`, `next_steps`,
  optional `quality`) and `AuditResult` live in `protocol/contracts.py`.

## 8. The teacher

- `learn` is an in-session command. It abandons the current practice session (nothing is
  recorded), then opens a `learn>` loop on the item's topic.
- The teacher sees the topic, the curriculum title and a compact learner summary; it
  never sees the statement, the item id, the files, the tests or any evidence.
- Commands: any text asks the teacher; `practice` returns to a fresh practice session;
  `done`/`quit` ends; `help` lists.
- The conversation is in memory for this loop. AI calls are recorded with the practice
  session id and purpose `teacher`; the transcript is not stored.
- An AI failure prints one line and keeps the loop; `practice`/`done` still work.

## 9. The reviewer

- After `submit` has recorded the attempt, evidence, grade and card, the command calls the
  reviewer with the statement, submission files, evidence, grade and claims.
- A valid `ReviewResult` is stored in `reviews` (attempt id, agent `reviewer`, JSON) and
  rendered: summary, strengths, improvements, next steps, optional quality.
- The review is **advisory**: it does not change the grade, the card or the evidence.
- A model/parse failure prints "review unavailable" and stores nothing; the attempt stays.

## 10. Data model — schema version 3

Additive on v2:

```sql
ALTER TABLE sessions ADD COLUMN hint_level INTEGER NOT NULL DEFAULT 0;

CREATE TABLE session_turns (
    session_id TEXT NOT NULL REFERENCES sessions(session_id) ON DELETE CASCADE,
    turn_id INTEGER NOT NULL,
    role TEXT NOT NULL CHECK (role IN ('student', 'tutor')),
    content TEXT NOT NULL,
    created_at TEXT NOT NULL,
    PRIMARY KEY (session_id, turn_id)
);

CREATE TABLE ai_calls (
    call_id INTEGER PRIMARY KEY AUTOINCREMENT,
    session_id TEXT,
    purpose TEXT NOT NULL CHECK (purpose IN ('tutor','teacher','reviewer','auditor')),
    provider TEXT NOT NULL,
    model TEXT NOT NULL,
    prompt_sha256 TEXT NOT NULL,
    latency_ms INTEGER NOT NULL,
    prompt_tokens INTEGER,
    completion_tokens INTEGER,
    created_at TEXT NOT NULL
);
```

- `Session.hint_level` and `Turn` are domain values; `AiCall` is a provenance value.
- `Repo` gains `save_turn`, `turns`, `save_ai_call`, `save_review`. The `reviews` table
  already existed; `save_review` is the first writer.
- `save_session`/`active_session`/`save_submission` carry `hint_level`; the phase-2
  session tests keep passing with the default 0.
- The migration is tested against a hand-built v2 database (the two new tables and the
  column), and fresh databases get v3 directly.
- `AI` rows are provenance, never evidence; no scheduling reads them.

## 11. Session UX

Inside a solving session:

| input | behaviour |
|---|---|
| `open`, `check`, `submit`, `quit`, `statement`, `help` | as in phase 2 |
| `learn` | abandon and open the teacher loop |
| any other text | ask the tutor at the current level |

- The tutor answer is rendered as Markdown under a dim `tutor · level N` title.
- A withheld answer prints the reason (leak or audit failure) and leaves the level.
- After submit, the review is rendered after the evidence/grade; then the session ends.
- A failed AI never blocks `check`, `submit`, `learn` exit, `practice`, or `quit`.

## 12. Work packages

Each gets a worktree and branch off `main`; the orchestrator reviews and merges.

### P3-A — model gateway (branch `p3/llm`)

Owns `src/dojo/adapters/llm/`, `src/dojo/adapters/toml_settings.py`, the settings tests,
and gateway tests. Implements `Chat` for DeepSeek/OpenAI (OpenAI-compatible), Anthropic
(JSON tool), mock; keys, base URL, timeouts, one retry, typed errors, JSON mode, token
usage. Uses `httpx.MockTransport` for tests; no network. Adds `[llm].base_url` to the
settings template/load/save. Acceptance: request/response shapes for all three wires;
missing key/401/429/5xx/network/timeout/retry; mock answers; base URL; settings
round-trip; lazy imports; files <150.

### P3-B — session/turn/provenance store (branch `p3/store`)

Owns `src/dojo/adapters/sqlite/` and store tests. Schema v3, the migration, `hint_level`
on sessions, `session_turns`, `ai_calls`, `save_review`, the `Repo` methods, round-trip
and atomicity tests. Acceptance: fresh v3; v2->v3 upgrade preserving data; turns ordered;
AI calls round-trip; reviews one per attempt; session hint level; phase-2 store and
session tests still pass; files <150.

### P3-C — agent runtime (branch `p3/agents`)

Owns `src/dojo/domain/hints.py`, `src/dojo/app/ai/`, and agent tests. Implements hint
policy parse/default/next-level, capability resolution, default prompts, the four
context builders, tutor+audit, teacher, reviewer. Tests use a scripted `Chat` double and
assert no evidence in the tutor/teacher/audit contexts, no item statement in the teacher,
the audit's fail-closed behavior, the level rules, the JSON parsing/retry, and the
review's advisory nature. Acceptance: all of the above; no network; files <150; agent
errors are values/typed, never session crashes.

### P3-D — session integration and the example (branch `p3/session`)

Owns `runtime/compose.py` (`Context.chat`, build the gateway), `runtime/commands/daily.py`
(tutor/learn/reviewer), `ui/`, `app/enroll.py`? (no), `curriculum-kit/example/` (prompts,
hints, capabilities), the hint-policy validation in the loader, and the session tests.
Depends on A/B/C. Implements the `ask` path, the `learn>` loop and `practice` handoff,
the post-submit review, AI provenance recording, the mock demo, and the example prompts.
Acceptance: a scripted `Chat` drives tutor/audit/teacher/review; a withheld answer keeps
the level; AI failure doesn't block; review stored/rendered; `learn` handoff; the mock
demo end to end; all checks.

## 13. Definition of done

- With `provider = "mock"`, the example session answers a tutor question (audited), enters
  `learn`, returns with `practice`, submits, shows a review, and records `ai_calls`,
  `session_turns` and the `reviews` row.
- A scripted failing/leaking auditor withholds the answer and does not advance the level.
- A real provider path is implemented and unit-tested at the wire level; no live test.
- `pytest`, `ruff check`, `ruff format --check`, `ty check` pass.
- The curriculum contract documents the capability prompts, the hint policy format and
  the audit/review JSON; the example is the executable specification.
- No A2A, NeetCode content, post-solve conversation or revision flow was added.

## 14. Risks

- **Leakage through a weak auditor.** Fail-closed is the only defensible default; a
  malformed audit is not a pass. The curriculum's hint policy must be explicit enough for
  the auditor to judge.
- **Provider drift.** Three wires, JSON modes and token accounting differ. The gateway
  isolates them; tests pin the request/response shapes.
- **Prompt/context coupling.** The engine sends a typed view; the curriculum prompt must
  not ask for evidence it cannot see. The context tests enforce the views.
- **Cost/latency.** The tutor and auditor are two calls per question. The budgets and the
  mock keep the loop usable; no streaming this phase.
- **Hint policy semantics.** The reset markers are a curriculum convention, not semantic
  understanding; a student who says "I'm stuck" in other words gets the next level. The
  contract says so; phase 5 can refine.
- **Teacher persistence.** The teacher transcript is in memory; a crash loses it. The AI
  calls remain. A later phase can persist it if it earns its keep.
- **Test isolation.** The agent tests use a scripted Chat; the session tests use the mock;
  no API key or network is required.

## 15. Landing

Phase 3 landed 2026-10-27 with `main` at 458 passing tests, clean `ruff`, `ruff format`
and `ty`. The real example server was driven with the mock provider and a real sqlite
store:

```text
dojo> why does a set help here?
tutor · level 0 (articulate)          # audited mock answer, level 0 -> 1
dojo> learn
learn · dojo example · Basics         # topic/learner only; no item statement
learn> what is a hash table?
teacher · Basics
learn> practice
Starting a fresh practice session.    # abandoned attempt, new session
dojo> why is upper() okay on empty?
tutor · level 0 (articulate)
dojo> check
check exited 0
dojo> submit
tests · machine · pass · 5/5 private cases passed
Grade: 3 (pass) · Next review: in 2 days
review · advisory, the grade stands  # summary/strengths/improvements/next steps/quality
```

The run recorded six `ai_calls` (tutor, auditor, teacher, tutor, auditor, reviewer; all
provider/model `mock` with 64-character prompt hashes), two sessions (`abandoned` with
`hint_level=1`, then `completed` with `hint_level=1`), student+tutor turns on both, an
attempt with `hint_count=1`, and one `reviews` row with `agent="reviewer"`.

With a real MCP evaluator but **no API key**, the same session showed
`tutor · withheld / the tutor is unavailable: DEEPSEEK_API_KEY is not set`, still ran
`check` and `submit`, recorded the grade/card, and printed `review unavailable`. The
practice loop never depends on a provider.

The one shared fix from integration: `app/submit.py` now counts the student's tutor turns
as `attempts.hint_count` instead of hardcoding zero. Deliberate remainders: the teacher
transcript is in memory; a failed reviewer parse stores no `AiCall`; JSON parsing is strict;
the hint policy's reset markers are a convention, not semantic understanding.

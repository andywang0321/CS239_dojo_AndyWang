# Phase 4 — the A2A reviewer

Status: complete 2026-10-27. This is the work plan and record for the fourth slice of the rebuild.

## 1. Goal

The post-solve review can come from an **A2A agent** instead of the engine's LLM:

- a curriculum declares `[agents.<id>]` with a URL and a `[capabilities.review]` with
  `impl = "a2a"`, `agent = "<id>"`, `skill = "<skill>"`;
- enrollment discovers the agent card and verifies the skill;
- after `submit`, dojo sends the `review.v1` request to the agent through the official
  A2A SDK, parses the `ReviewResult`, stores it in `reviews`, records the provenance, and
  renders the same advisory critique;
- one real A2A reviewer agent ships in the kit as the reference implementation.

Demo at the end:

```text
$ uv run python curriculum-kit/a2a-reviewer/server.py     # the agent
$ dojo enroll curriculum-kit/example                      # the card probe finds "review"
$ dojo
dojo> check
dojo> submit
Grade: 3 (pass)
review · a2a · reviewer/review
[summary, strengths, improvements, next steps, quality]
```

The LLM reviewer remains a first-class capability; this phase adds a second
implementation of the same `ReviewResult` contract.

## 2. Non-goals

- No A2A for the tutor, teacher or leak auditor. One real remote capability — the
  reviewer — is enough to prove the boundary; the resolver reports the others
  unavailable for `impl = "a2a"`.
- No agent lifecycle management. The curriculum/user starts the A2A agent; dojo
  discovers the card over HTTP, it does not spawn a server.
- No remote authentication, card signatures, push notifications, streaming UI, tasks
  that require input, or multi-turn A2A. The review is one message request/response.
- No NeetCode content port. The NeetCode curriculum in phase 5 can reuse the agent and
  contract; its own prompt/policy lands there.
- No new top-level commands and no provider/API-key change.

## 3. Manifest: `[agents.*]`

The manifest gains a first-class agent declaration (the capability's `agent`/`skill`
fields already existed, but there was no declaration section):

```toml
[agents.reviewer]
url = "http://127.0.0.1:8765/"

[capabilities.review]
impl = "a2a"
agent = "reviewer"
skill = "review"
```

- `url` is the agent base URL. The card is discovered at
  `/.well-known/agent-card.json` (the A2A well-known path). It must be an `http` or
  `https` URL; the loader validates it statically.
- `agent` must name a declared agent; `skill` must be a non-empty string. The loader
  reports every missing reference. The remote card's skills are checked at enrollment,
  not statically.
- `impl = "llm"` and `"default"` keep the phase-3 behavior. The review command decides
  from `impl`; the other capabilities reject `a2a` with a clear "not available in this
  phase" instead of crashing.
- `Curriculum` gains `agents: Mapping[str, Agent]` (id + URL); `Catalog` and the loader
  map the new section. Existing manifests without `[agents]` are unchanged.
- The declarations are part of the persisted catalog: `curricula.agents_json`, schema
  v4 with an additive v3->v4 migration, so `repo.curriculum()` returns the agents after a
  real enrollment. Without this the review command would lose the declaration.

## 4. `review.v1`

The engine→agent request and the agent→engine result are JSON text parts in the A2A
message. The executable models live in `dojo/protocol/contracts.py`:

```json
{
  "contract": "review.v1",
  "curriculum": "example",
  "item": "shout",
  "statement": "...",
  "files": [{"path": "solution.py", "content": "..."}],
  "evidence": [
    {"evaluator": "tests", "assurance": "machine", "outcome": "pass", "summary": "5/5"}
  ],
  "grade": 3,
  "claims": {}
}
```

The response is the existing `ReviewResult` (`summary`, `strengths`, `improvements`,
`next_steps`, optional `quality`). The agent sees the submitted files, evidence, grade
and claims; it never sees hidden tests, a reference solution or the student's history.
The review remains advisory: it never changes the grade, card or evidence.

The agent card's `review` skill declares the same modes (`application/json` text or
`text/plain`); the engine validates the skill id at enrollment and sends the request as
one JSON text part. A malformed result is a review failure, not a crash; nothing is
stored.

## 5. The A2A client adapter

`a2a-sdk 1.3.x` (protocol v1.0, protobuf types) is the official client and server.

- `adapters/a2a.py` (or a small package), lazy SDK imports:
  - `skills(agent) -> frozenset[str]`: resolve the agent card at the declared URL with
    `A2ACardResolver`, return the skill ids. This is the enrollment probe and the
    resolver's availability check.
  - `review(agent, skill, request, now) -> A2AReviewOutcome`: resolve/build the card,
    `create_client`, build one `SendMessageRequest` with a JSON text `Part` (`ROLE_USER`),
    read the `StreamResponse`s, extract the final text/artifact with the SDK helpers,
    parse `ReviewResult`, and return the result plus latency and request SHA-256.
  - Errors — card unreachable, missing skill, transport/timeout, non-completed task,
    missing text, invalid JSON — become a typed `A2AReviewOutcome(error=...)`; the
    session prints `review unavailable` and the attempt stays.
- A2A review provenance uses the existing `ai_calls` table: purpose `reviewer`,
  provider `"a2a"`, model `"<agent>/<skill>"`, the request SHA-256, latency and null
  tokens. It is provenance, not evidence.
- The adapter is constructed once in `runtime/compose.py`; `Context` gains `agent_probe`
  (enrollment) and `a2a` (review), both satisfied by the same adapter. The SDK import is
  lazy so `dojo --help` does not pay for protobuf/FastAPI.
- Enrollment (`app.enroll`) verifies every declared `a2a` capability's agent card and
  skill after the install is committed and the manifest is re-loaded. A missing card or
  skill is an `EnrollmentFailure`; the installed files stay and nothing is enrolled. The
  existing MCP tool probe runs first.
- The A2A client timeout is the review budget (180 s); one request/response, no retry
  beyond the SDK's transport behavior. A2A is not a streaming UI.

## 6. Review routing

`runtime/commands/review.py` currently assumes the LLM spec. It gains a small target
resolver:

- capability absent / `llm` / `default` → the phase-3 `reviewer.review` path;
- capability `a2a` → resolve the declared agent and skill, build `ReviewRequest`, call
  the A2A adapter, store `reviews` + `ai_calls`, render the same UI;
- capability `mcp` or unavailable → print `review unavailable` and store nothing.

The post-submit flow, the advisory rule, the store shape and the UI are unchanged.

## 7. The one real agent

`curriculum-kit/a2a-reviewer/` is a small uv project, independent of the dojo package:

- `server.py` builds the official `AgentCard` (`supported_interfaces` JSON-RPC at the
  local URL, a `review` `AgentSkill`), an `AgentExecutor`, an `InMemoryTaskStore`, a
  `DefaultRequestHandler`, and mounts `create_agent_card_routes` +
  `create_jsonrpc_routes` on a Starlette app; `uvicorn` serves it on `127.0.0.1:8765`.
- The executor uses the **message-only** streaming pattern: parse the `review.v1`
  request from the user text, compute a deterministic `ReviewResult` from the evidence
  and grade (summary, strengths for passes, improvements for failures/unresolved, next
  steps, quality), and enqueue one `Role.ROLE_AGENT` text message with the JSON result.
- The deterministic review is real A2A logic, not an LLM: it runs offline and proves the
  protocol. The NeetCode curriculum can replace the review body with its own reviewer
  later without changing the wire.
- The project carries its own `pyproject.toml`/`uv.lock` with `a2a-sdk[fastapi]` and
  `uvicorn`, a README (run command, card URL, port, request contract) and tests for the
  card, executor and review logic. It is a reference agent, not curriculum content.
- The NeetCode curriculum in phase 5 reuses the protocol and can copy/adapt the agent.

## 8. Example integration

The example curriculum becomes the living A2A demo:

```toml
[agents.reviewer]
url = "http://127.0.0.1:8765/"

[capabilities.review]
impl = "a2a"
agent = "reviewer"
skill = "review"
```

- The LLM reviewer prompt (`prompts/reviewer.md`) stays in the example as the documented
  LLM fallback; the capability selects A2A. The engine's LLM review path is covered by
  the agent unit tests and a test copy of the example with `impl = "llm"`.
- The example README documents starting the agent before enrolling and running the
  session. The private evaluator cases and solutions still never appear in any prompt or
  agent request beyond the submitted files.
- The phase-3 tests that enroll or run the example update to either use a fake A2A probe
  or a temporary LLM-review copy, so the existing MCP/LLM coverage stays offline. The
  real A2A test starts the reference agent (in-process ASGI or a child process) and
  exercises enroll → submit → A2A review → `reviews`/`ai_calls`.
- The demo uses the real MCP evaluator, the real A2A agent, and a fake editor; no LLM
  key is required for the review.

## 9. Work packages

### P4-A — engine A2A core (branch `p4/a2a`)

Owns `protocol/models.py` (agent section), `protocol/catalog.py`, `domain/catalog.py`
(the Agent value), `protocol/validate_items.py` (a2a/agent validation), `app/a2a.py`, the
minimal `adapters/sqlite/` catalog-agents persistence (schema v4, authorized), the store
tests, `adapters/a2a.py`, `app/enroll.py`, `runtime/compose.py`,
`runtime/commands/review.py`, and their tests. Implements the manifest/loader, the A2A
client adapter, the enrollment probe, the review routing and provenance. Tests use a
fake HTTP transport or a fake A2A port; no network. Acceptance: missing agent/skill
fails; bad URL fails; the LLM path unchanged; A2A success stores the review/`AiCall`;
A2A failure prints and stores nothing; the SDK import stays lazy; files <150.

### P4-B — reference A2A reviewer (branch `p4/reviewer`)

Owns `curriculum-kit/a2a-reviewer/` only. Builds the official-SDK server and card, the
deterministic `review.v1` executor, the uv project/lock, README and tests. Acceptance:
the card is served at the well-known path; the `review` skill is present; a valid request
returns a valid `ReviewResult`; an invalid request returns an A2A error/status rather
than crashing; the server runs on the documented port; the project is self-contained.

### P4-C — example, demo and tests (branch `p4/integration`)

Depends on A and B. Owns `curriculum-kit/example/` (agent/review capability, README),
the phase-3 test updates, the real A2A integration test and the demo. Acceptance: the
example enrolls only when the agent card/skill is reachable; the real submission is
reviewed over A2A and stored; the agent-down/unknown-skill/timeout paths degrade without
losing the attempt; the LLM review path is still tested; all checks pass.

## 10. Definition of done

- With the reference agent running, the example enrolls, submits and shows an A2A review;
  `reviews` has one row and `ai_calls` has a `reviewer/a2a` row with the agent/skill and
  request hash.
- With the agent down, enrollment fails with a clear card error; with the agent down at
  review time, the grade/card/attempt are recorded and the review is unavailable.
- The manifest without `[agents]` is unchanged; the LLM review still works.
- `pytest`, `ruff check`, `ruff format --check`, `ty check` pass; no network in the
  default suite except the explicitly local reference-agent test/demo.
- Docs describe the agent declaration, `review.v1`, the card/skill probe and the
  reference agent.

## 11. Risks

- **A2A SDK churn.** 1.3 is protobuf-based and the route/client API changed from 0.3.
  Pin `>=1.3,<2`; keep the SDK in one adapter; test at the wire boundary.
- **Agent lifecycle.** The user must start the agent. Enrollment fails closed if the
  card/skill is missing; the session degrades if it disappears mid-session. The README
  documents the run command.
- **Data boundary.** The submission, statement, evidence and grade leave the machine for
  the agent. This is the curriculum author's choice; the engine sends only the review
  view, never hidden tests, a reference solution or history. No credentials are sent;
  the local reference agent has no auth. Remote auth is a later concern.
- **Example tests.** The example now needs an agent for enrollment; the offline tests
  must use a fake probe or a temporary LLM-review copy. The real A2A test must control
  the agent lifecycle and port.
- **Deterministic reference review.** The shipped agent is a protocol reference, not an
  intelligent NeetCode reviewer; the phase-5 curriculum can replace its body.
- **Card/skill drift.** The card can change after enrollment; the review re-resolves the
  card and verifies the skill, failing closed if it moved.
- **Provenance.** An A2A call is recorded as `provider = "a2a"`, model
  `agent/skill`; it is not an LLM call and never evidence.

## 12. Landing

Phase 4 landed 2026-10-27 with `main` at 493 passing tests plus the reference agent's 17
tests in its own project; `ruff`, `ruff format` and `ty` are clean in both. The real demo
used the reference agent, the real example MCP server, a real SQLite store and a fake
editor:

```text
dojo enroll .scratch/p4-demo/example
Enrolled dojo example (example) · 3 items · active: yes   # card + MCP probes

dojo> check
check exited 0
dojo> submit
Grade: 3 (pass) · Next review: in 2 days
review · advisory, the grade stands
Summary: Review of shout in example: grade 3 (pass); 1 of 1 evaluator reports passed.
Strengths: tests passed with machine assurance: 5/5 private cases passed
Next steps: Move on to the next item; the recorded grade stands.
Quality: 0.80/1
```

The database recorded one `reviews` row with `agent = "reviewer/review"`, one `ai_calls`
row (`reviewer` / `a2a` / `reviewer/review`, 64-char request SHA, 51 ms, null tokens), the
attempt (`shout`, grade 3, pass), the card (reps 1, stability 2.4, difficulty 4.93), the
evidence (`tests`/machine/pass) and the persisted `curricula.agents_json`
(`{"reviewer":{"url":"http://127.0.0.1:8765/"}}`). The agent log showed the enrollment
card GET, the review card GET and one JSON-RPC POST 200.

The failure paths are covered and were verified live:

- agent down at enrollment: enrollment fails with a card error, keeps the installed files,
  saves/enrolls nothing;
- enrolled while up, then stopped before submit: grade/card/attempt are recorded,
  `review unavailable` is printed and no `reviews`/`ai_calls` row is written;
- missing skill: enrollment fails with the available skills, after exactly one card fetch.

The schema is v4 (`curricula.agents_json`, additive v3->v4); the A2A client, enrollment
probe, review routing and provenance are in the engine; the example's canonical review is
A2A; the phase-3 LLM review is still tested through a temporary `impl = "llm"` copy.

Deliberate remainders: A2A is implemented only for `review`; there is no remote auth,
card signature, streaming UI, push notification or multi-turn task; the shipped agent is
a deterministic protocol reference, not the NeetCode reviewer; the review UI keeps the
phase-3 advisory line while `Review.agent` carries `reviewer/review`; the real A2A test is
loopback-only with a cold-cache caveat; the 180 s timeout path is unit-tested, not
end-to-end. Phase 5 is the NeetCode-150 curriculum port, reusing this contract and agent.

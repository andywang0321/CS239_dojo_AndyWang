# dojo reference A2A reviewer

A small, self-contained [A2A](https://a2a-protocol.org/) agent that serves the
`review` skill for dojo's `review.v1` contract. It is the reference implementation of
the agent side of the A2A review wire, not the final NeetCode reviewer.

It exists so that the engine's A2A client can be exercised against a real A2A server
and a real agent card without an LLM key, a remote service or NeetCode content. The
review body is deterministic on purpose: it proves the protocol and the evidence
boundary, and leaves intelligent review to a curriculum's own agent later.

## Run it

```bash
cd curriculum-kit/a2a-reviewer
uv sync
uv run python server.py
```

It serves:

- the agent card at `GET http://127.0.0.1:8765/.well-known/agent-card.json`
- the A2A JSON-RPC endpoint at `POST http://127.0.0.1:8765/` (protocol v1.0,
  `JSONRPC` binding)

The process stays in the foreground; stop it with Ctrl-C. dojo never starts the agent
for you, so leave it running while you enroll and submit. A curriculum declares it in
its manifest as:

```toml
[agents.reviewer]
url = "http://127.0.0.1:8765/"

[capabilities.review]
impl = "a2a"
agent = "reviewer"
skill = "review"
```

## The card and the skill

The card has one `JSONRPC` interface at protocol version `1.0`, JSON input/output
modes, `streaming = false`, and one skill:

| field | value |
|---|---|
| `id` | `review` |
| `tags` | `review` |
| input mode | `application/json` |
| output mode | `application/json` |

Enrollment resolves the card and checks the skill id. A review is one message request
and one message response; there are no tasks, no streaming and no multi-turn state.

## Wire shapes

The request is one JSON text part with `role = ROLE_USER`:

```json
{
  "contract": "review.v1",
  "curriculum": "example",
  "item": "shout",
  "statement": "Shout a string: return it uppercased with a trailing exclamation mark.",
  "files": [{"path": "solution.py", "content": "def shout(text): ..."}],
  "evidence": [
    {"evaluator": "tests", "assurance": "machine", "outcome": "pass", "summary": "5/5"}
  ],
  "grade": 3,
  "claims": {}
}
```

The response is exactly one `ROLE_AGENT` text message. Its text is a `ReviewResult`:

```json
{
  "summary": "Review of shout in example: grade 3 (pass); 1 of 1 evaluator reports passed.",
  "strengths": ["tests passed with machine assurance: 5/5"],
  "improvements": [],
  "next_steps": ["Move on to the next item; the recorded grade stands."],
  "quality": 0.8
}
```

The executable shapes are mirrored in `a2a_reviewer/contracts.py`; they match
`dojo/protocol/contracts.py` and the project does not import the engine. Extra fields
are rejected, the contract tag is `review.v1`, and `quality` is optional in `0..1`.

## What the deterministic review says

`a2a_reviewer/review.py` reports only what the request contains:

- summary names the grade (`grade 1 (fail)`, `grade 2 (partial)`, `grade 3 (pass)`,
  `grade 4 (distinction)`) or says the submission is `ungraded`, plus how many
  evaluator reports passed;
- each `pass` evaluator becomes a strength, including its assurance and summary;
- each `fail`, `partial`, `error` or `unresolved` evaluator becomes an improvement with
  advice for that outcome;
- next steps name the evaluators that need attention, or say there is no evidence to
  review yet;
- quality is derived from the grade alone: `1 -> 0.2`, `2 -> 0.5`, `3 -> 0.8`,
  `4 -> 1.0`; an ungraded submission has `quality = null`.

It never awards a grade, invents a finding, or claims the solution is correct. The
review is advisory; the recorded grade, card and evidence are the engine's.

A malformed or non-`review.v1` request is not an exception. The executor returns a
single agent text message starting with `review unavailable:`, which the engine reports
as an unavailable review.

## Layout

| path | role |
|---|---|
| `server.py` | uvicorn entry point on `127.0.0.1:8765` |
| `a2a_reviewer/card.py` | the `AgentCard` and `review` skill |
| `a2a_reviewer/contracts.py` | the local `review.v1` / `ReviewResult` Pydantic mirror |
| `a2a_reviewer/review.py` | the deterministic review body |
| `a2a_reviewer/executor.py` | message-only `AgentExecutor` |
| `a2a_reviewer/app.py` | card routes + JSON-RPC route on a Starlette app |
| `tests/` | review, executor and real-server-over-ASGI tests |

## Tests and checks

The suite is offline and deterministic; the server tests use
`httpx.ASGITransport` against the real app, so no port is bound and no network is used.

```bash
uv sync
uv run pytest
uv run ruff check .
uv run ruff format --check .
uv run ty check .
```

## A production reviewer

The agent is a protocol reference. A production curriculum can copy or
adapt this project and replace `review.py` with its own review body, prompts or model
behind the same `review.v1` request and `ReviewResult` response. The card, discovery,
message-only executor and JSON-RPC implementation can stay as they are; the wire does
not change.

This agent ships no curriculum content, no hidden tests, no reference solution and no
credentials. It is local-only: no authentication, push notifications, streaming or task
lifecycle is implemented, matching this reference's non-goals.

# dojo example

A complete, tiny curriculum. It is the executable specification of the manifest, the
loader's test double and the skeleton a new curriculum copies.

- Two modules, three exercises (`shout`, `sum_evens`, `dedupe`).
- Every exercise has a statement, a workspace template and a visible `check.py`.
- Content is CC0. It is safe to copy.

## The evaluator server

`server.py` is a local stdio MCP server. It exposes one tool, `tests.run`, named by the
`tests` evaluator in `curriculum.toml`. The tool receives one `assessment.v1` request with
the submitted files and returns one result: `pass` or `fail`, a score, a summary and one
detail per case.

The cases are **private**. The visible `check.py` in each workspace only covers the
examples in the statement; `server.py` adds cases that are deliberately not in the visible
check. A submission that is tailored to `check.py` therefore fails. The server writes the
submitted files into a temporary directory and runs the cases in a fresh interpreter with
a timeout, so a broken or hostile solution cannot crash the evaluator. An exception in
the student's code is a failed case, not a server error.

The curriculum owns its runtime: `[server].command` is
`["uv", "run", "--project", ".", "python", "server.py"]`. The first enrollment creates a
`.venv` here from `pyproject.toml` and `uv.lock`; dojo installs nothing. Run the server by
hand from this directory with:

```bash
uv run python server.py
```

## The agents

The manifest declares four capabilities and one remote agent:

| capability | implementation | file | role |
|---|---|---|---|
| `assist` | `llm` | `prompts/tutor.md` | in-solve tutor, constrained by `policies/hints.toml` |
| `audit` | `llm` | `prompts/leak.md` | leak auditor; a malformed verdict withholds the answer |
| `instruct` | `llm` | `prompts/teacher.md` | topic teacher in the `learn>` loop; never sees the exercise |
| `review` | `a2a` → `reviewer`/`review` | `prompts/reviewer.md` (fallback) | post-solve JSON review, stored and advisory |

The tutor, teacher and auditor prompts are subject-specific (Python, strings, loops and
collections) and deliberately say nothing about these exercises' private cases or
solutions. The hint ladder in `policies/hints.toml` runs from `articulate` to
`pseudocode`; the engine appends the current level to the tutor prompt and sends the same
level text to the auditor. The teacher gets the curriculum title, the topic and a compact
learner summary, never the item statement, id, files or evidence.

### The A2A review

The review leaves the engine over the [A2A](https://a2a-protocol.org/) protocol. The
manifest declares the agent and selects it for the review capability:

```toml
[agents.reviewer]
url = "http://127.0.0.1:8765/"

[capabilities.review]
impl = "a2a"
agent = "reviewer"
skill = "review"
```

The reviewer is the reference agent in
[`../a2a-reviewer/`](../a2a-reviewer/). Start it before enrolling and leave it running:

```bash
uv run --project curriculum-kit/a2a-reviewer python curriculum-kit/a2a-reviewer/server.py
```

It serves its card at `http://127.0.0.1:8765/.well-known/agent-card.json` and one skill,
`review`. `dojo enroll` resolves the card and checks that the skill exists; if the agent
is down or the skill is missing, enrollment fails and keeps the installed files. The
agent needs no LLM key and no network beyond loopback.

After `submit`, dojo sends one `review.v1` JSON message (the statement, the submitted
files, the evaluator evidence, the grade and the claims) and receives one `ReviewResult`
JSON message. The review is stored in `reviews`, recorded in `ai_calls` as `a2a` with the
`reviewer/review` label and the request hash, and rendered like the LLM review. It is
advisory: the grade, evidence, card and attempt are already recorded and never change.

### The data boundary

The agent sees only the review view: the item statement, the submitted files, the
evaluator evidence (outcome and summary), the grade and any claims. It never sees hidden
test cases, a reference solution or the student's history. A remote agent is the
curriculum author's choice, and the same boundary applies: the submission leaves this
machine when you submit under a curriculum that points at a remote URL. The shipped
reference agent is local-only; it sends no credentials and no provider key is forwarded.
The private evaluator cases and solutions still never appear in any prompt or agent
request.

### The LLM fallback

`prompts/reviewer.md` is kept as the documented LLM fallback. To use the engine's own
reviewer instead of the agent, change the capability back to the phase-3 form:

```toml
[capabilities.review]
impl = "llm"
prompt = "prompts/reviewer.md"
model = "reviewer"
```

The `[agents.reviewer]` declaration may stay unused. The LLM review needs a configured
provider; the A2A review does not. Both implementations return the same `ReviewResult`
and are advisory.

With no provider key, `dojo` still starts, checks, submits and gets the A2A review; only
the tutor, teacher and auditor report the missing key. To see the whole loop offline,
set the mock provider in `~/.config/dojo/settings.toml` (or your `$DOJO_CONFIG_DIR`):

```toml
[llm]
provider = "mock"
```

Then `dojo`, ask a question, run `learn`, answer the teacher, type `practice`, `check` and
`submit`. The mock answers deterministically and records real `ai_calls` rows.

## Using it

Start the reference agent first, then enroll and practice:

```bash
uv run --project curriculum-kit/a2a-reviewer python curriculum-kit/a2a-reviewer/server.py
dojo enroll ./curriculum-kit/example
dojo                 # start the practice session
dojo progress
```

The evaluator contract is documented in `docs/curriculum-contract.md`; the executable
result models are `src/dojo/protocol/contracts.py`.

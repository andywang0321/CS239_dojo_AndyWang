# Curriculum reference

This is the normative reference for curriculum authors. dojo's loader enforces it and
collects every refusal rather than stopping at the first. For a guided introduction, read
[Build a curriculum](curriculum-authoring.md) first.

## 1. What a curriculum is

A curriculum is a directory with a manifest and the content the student sees. A separate
curriculum repository is named `<curriculum-id>.dojo`, where the id is the manifest's
`[dojo].id`. The in-engine `curriculum-kit/example` is a directory used by the tests and
is not a published repository; the NeetCode curriculum is `neetcode-150.dojo`.

```
my-curriculum.dojo/
  curriculum.toml          # required
  content/                 # statements and workspace templates
  server/                  # the MCP tool server (optional)
  agent/                   # the optional A2A agent server
  README.md
```

dojo reads only the paths the manifest declares. Everything else — oracles, references,
hidden tests, prompts that would give an answer away — belongs in the server's private
tree and is never copied into a workspace or sent to an in-solve agent.

A curriculum is installed under `DOJO_CURRICULA_DIR/<id>`: a git clone for a remote
source, a symlink for a local working copy. Re-enrolling is how a curriculum updates.

## 2. The manifest

```toml
[dojo]
format = 1
engine = ">=0.1,<1"
id = "example"
title = "dojo example"
version = "0.1.0"
source = "https://example.invalid/dojo-example"
license = "CC0-1.0"
contracts = ["assessment.v1"]

[display]
topic = "Module"
item = "Exercise"
outline = "Path"
difficulty = ["intro", "core"]

# The command runs in the curriculum root; transport is "stdio".
[server]
command = ["uv", "run", "--project", ".", "python", "-m", "example_curriculum.server"]
transport = "stdio"

[[topic]]
id = "basics"
title = "Basics"
summary = "Warm up with strings and loops."
prereqs = []

[[topic]]
id = "collections"
title = "Collections"
summary = "Deduplicate and count."
prereqs = ["basics"]

[[item]]
id = "shout"
topic = "basics"
title = "Shout"
difficulty = "intro"
statement = "content/shout/statement.md"
workspace = "content/shout/workspace"
check = ["python", "check.py"]
evaluators = ["visible"]
claims = []

[[evaluator]]
id = "visible"
tool = "assess.visible"
assurance = "machine"
required = true
timeout = 30
```

At least one `[[topic]]` and one `[[item]]` are required. A topic may hold only retired
items; an item may declare no evaluators.

### `[dojo]`

| key | type | meaning |
|---|---|---|
| `format` | integer | manifest format; `1` is the only accepted value |
| `engine` | string | a PEP 440 specifier checked against the running dojo version |
| `id` | string | `[a-z][a-z0-9-]*`; the identity namespace for cards and history |
| `title` | string | display title |
| `version` | string | the curriculum's own semantic version |
| `source` | string | non-empty provenance: where the material came from |
| `license` | string | non-empty SPDX id, or `private` meaning never publish |
| `contracts` | list | contract versions the curriculum implements |

### `[display]`

The words the student sees. `topic`, `item` and `outline` are singular nouns (`Pattern`,
`Problem`, `Roadmap`). `difficulty` is an ordered list of labels; an item's difficulty must
be one of them when the list is non-empty.

### `[server]`

`command` is an argv list run with the curriculum root as the working directory.
`transport` is `stdio`. dojo starts the server at enrollment, lists its tools and verifies
that every declared `[[evaluator]].tool` exists; it starts it again for a submission. The
curriculum owns its runtime, dependencies and environment: dojo runs the command, it does
not install a package manager's packages. A server that cannot start, or that lacks a
declared tool, refuses enrollment.

The child inherits the MCP SDK's safe default environment (`PATH`, `HOME`, `SHELL`, `TERM`,
`USER`, `LOGNAME`) plus the package-manager cache settings `UV_CACHE_DIR`,
`UV_PYTHON_INSTALL_DIR`, `XDG_CACHE_HOME` and `UV_OFFLINE` when set. **dojo's `DOJO_API_KEY`
is never forwarded.** A curriculum that needs its own secrets reads them from its own
environment or a local `.env`; a per-curriculum environment declaration is a later
contract addition.

### `[[topic]]`

Order is declaration order. `prereqs` names earlier topics only; the loader rejects a cycle
or a forward reference. This keeps the roadmap a topological order rather than a second
graph algorithm.

### `[[item]]`

Order is declaration order within the topic. Paths are relative to the curriculum root and
must stay inside it. `workspace` is a directory whose contents are copied into the
student's workspace (or a single file). `check` is an optional argv command run in the
workspace; it is the student's visible check, never the verdict. `evaluators` references
`[[evaluator]].id`. `claims` names optional self-reported fields (`time`, `space`, …).
`external_id` is optional and unique inside the curriculum. `retired = true` keeps an item
addressable but out of the roadmap and the daily queue.

### `[[evaluator]]`

| key | meaning |
|---|---|
| `id` | referenced by items |
| `tool` | the MCP tool name |
| `assurance` | `machine`, `measured`, `judged` or `self` |
| `required` | whether a failure blocks a passing grade |
| `timeout` | seconds; the engine bounds one tool call |

`assurance` is the evaluator's own claim about the evidence it produces. The tool result
does not carry assurance; the engine records the manifest's value, so a tool cannot upgrade
its own evidence. `required` feeds the default grade policy. A tool that times out, errors,
or returns an invalid result becomes an `error` evidence row for that evaluator; a required
error leaves the submission ungraded.

### `[capabilities.*]`

```toml
[capabilities.assist]
impl = "llm"                 # llm | default | mcp | a2a
prompt = "prompts/tutor.md"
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

[capabilities.discuss]
impl = "llm"
prompt = "prompts/discussion.md"
model = "reviewer"
```

The five names are fixed: `assist` (in-solve tutor), `instruct` (teacher), `review`
(post-solve reviewer), `audit` (leak auditor), `discuss` (post-solve reviewer discussion).
`discuss` is optional; without it dojo uses its generic discussion prompt. `impl = "llm"`
runs the prompt on dojo's model gateway; `"default"` uses dojo's generic prompt; a missing
capability uses the default. `a2a` is supported for `review` (see below); the other A2A
kinds and `mcp` are accepted by the loader but reported unavailable rather than crashing. `model` is
a key into the user's `[models]`, never a vendor model name; the engine owns the provider
and key.

An `llm` capability's `prompt` path must exist and is the **system prompt**. The engine
adds a typed context message; a curriculum must not expect material it cannot see:

| capability | sees | never sees |
|---|---|---|
| assist | statement, workspace files, visible check output, prior tutor turns, hint level | evidence, hidden tests, reference solution |
| instruct | topic title/summary, learner summary, conversation | item statement/id, files, evidence |
| review | statement, submitted files, evidence, grade, claims | hidden tests, reference solution |
| discuss | statement, submitted files, evidence, grade, claims, stored review, conversation | hidden tests, reference solution, history |
| audit | candidate answer, level name and `may`, statement, files | evidence, reference solution |

The `audit` capability returns `AuditResult` JSON: `verdict` (`allow`, `revise` or
`block`), `reason`, and optional `revised`. A malformed or unavailable audit **withholds**
the tutor answer: the never-solve boundary fails closed; one JSON retry is allowed. The
`review` capability returns `ReviewResult` JSON: `summary`, `strengths`, `improvements`,
`next_steps` and optional `quality`. It is advisory and never changes a grade. The
executable shapes are in `dojo/protocol/contracts.py`; prompts may be overridden, the
shapes may not.

### `[[reflection]]` (post-solve questions)

```toml
[[reflection]]
id = "time_complexity"
prompt = "What is the time complexity of your solution? State the Big-O bound and justify it."

[[reflection]]
id = "space_complexity"
prompt = "What is the space complexity of your solution? State the Big-O bound and justify it."
```

These are the engine's structured Q&A: immediately after the student types `submit` and
before assessment, dojo asks each prompt in order, in a small panel, and reads one line
per answer. The answers are stored as the attempt's `claims` (`id -> answer`), sent to the
assessors and the reviewer, and kept in the database with the attempt. A curriculum with
no `[[reflection]]` asks nothing. An empty answer is recorded as an empty claim; the
reviewer can therefore say the claim is missing. The answer never changes the grade by
itself; a reviewer may point out a wrong or unjustified complexity, which is advisory.
The NeetCode 150 curriculum declares the two complexity questions above.

### `[agents.*]`

```toml
[agents.reviewer]
url = "http://127.0.0.1:8766/"
command = ["uv", "run", "--project", ".", "python", "-m", "reviewer.server"]
```

An `a2a` capability's `agent` names one of these declarations; `skill` names a skill the
agent card must expose. `url` is the base URL; it must be `http` or `https`, and the card
is discovered at the well-known path `/.well-known/agent-card.json`. `command` is an
optional argv started in the curriculum root when the card is not already reachable. The
engine probes first, starts the process with `dojo`, and stops the processes it started
when `dojo` exits; a command that exits before serving its card is an enrollment failure
with the last lines of its output. Without `command`, the agent must already be running,
as before. Enrollment probes every declared `a2a` capability's card and skill; a missing
card or skill fails enrollment and keeps the installed files. The remote agent is trusted
with the review view only: statement, submitted files, evidence, grade and claims — never
hidden tests, a reference solution or student history.

The only capability that supports `a2a` today is `review`:

```toml
[capabilities.review]
impl = "a2a"
agent = "reviewer"
skill = "review"
```

The engine sends one `review.v1` JSON message and expects one `ReviewResult` JSON message.
The review is advisory, stored in `reviews`, rendered like the LLM review, and recorded as
`provider = "a2a"` provenance; it never changes a grade or card. A missing, failed or
malformed agent leaves the attempt intact and reports `review unavailable`.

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

The agent returns `ReviewResult`: `summary`, `strengths`, `improvements`, `next_steps`
and optional `quality`. The A2A SDK version is 1.3.x (protocol v1.0); the engine uses its
JSON-RPC transport. The agent card must declare the `review` skill with JSON/text modes.

`[capabilities.assist].hint_policy` points to a TOML file:

```toml
reset_markers = ["stuck", "no idea"]

[[level]]
name = "articulate"
may = "Ask what they have tried and where they are stuck."

[[level]]
name = "conceptual nudge"
may = "Name an invariant; do not name a technique or write code."
```

Levels are ordered least-to-most revealing; a session starts at 0; a reset marker uses
level 0 for that answer; a delivered answer advances one level; a withheld answer does
not. The file needs at least one level with non-empty `name`/`may`; the loader validates
the path and the engine validates the contents when the capability is used.

### `[aliases]`

```toml
[aliases]
topics = { old_topic = "new_topic" }
items = { old_item = "new_item" }
```

Renames are declared, never implied. The loader stores them so history can be resolved.
A removed item with a card is `retired = true`, not a deletion.

## 3. Workspace semantics

- The workspace is a directory under dojo's workbench, one per session. dojo copies the
  declared template into it; it never renders or parses the template. A directory
  template is copied recursively; a file template is copied as one file. `__pycache__`,
  `.venv`, `.git`, `node_modules` and test caches are skipped.
- The statement is printed by the session and prepended as a docstring to `solution.py`
  in the workspace. It is not a separate file in the submission.
- The visible `check.py` is moved under `.dojo/` in the workspace, runs with the workspace
  as the working directory, and is shown to the student. Its output is stored on the
  session but is not evidence, and the hidden harness is excluded from the submission.
- The submission is a snapshot of the workspace, excluding the same caches and `.dojo/`.
  Non-UTF-8 files are skipped and named in the result details. Multi-file workspaces are
  the norm.
- The session is dojo's: the curriculum supplies the template, the check command and the
  evaluator tools; it never sees the session row or the student's history.
- A due card is served as a **warm-up** by re-solving the same item. A curriculum may
  declare a `variant` evaluator, but the engine does not yet use it to generate a new task.

## 4. The assessment contract

A submission is one MCP tool call per evaluator. The tool receives one argument,
`request`:

```json
{
  "request": {
    "contract": "assessment.v1",
    "curriculum": "example",
    "item": "shout",
    "files": [{"path": "solution.py", "content": "..."}],
    "claims": {}
  }
}
```

It returns a `structuredContent` object (or a JSON text fallback):

```json
{
  "contract": "assessment.v1",
  "outcome": "pass",
  "score": 1.0,
  "summary": "3/3 cases passed",
  "details": {"cases": [{"args": ["dojo"], "ok": true}]}
}
```

`outcome` is `pass`, `fail`, `partial`, `error` or `unresolved`; `score` is optional in
`0..1`; `details` is free-form JSON for the display. The result carries no assurance: the
manifest's evaluator declaration owns that claim. The executable models are
`dojo/protocol/contracts.py`.

A server that cannot start, a missing tool, a timeout, a tool error or a malformed result
becomes an `error` evidence row for that evaluator; it never crashes the session.

## 5. Validation

The loader refuses, and reports every problem it finds:

- a missing/malformed `[dojo]`, an unsupported `format`, an `engine` range that excludes
  this dojo, a malformed id or version;
- unknown keys (the manifest is strict), a duplicate topic or item id, a duplicate
  `external_id`;
- a prerequisite that is missing, forward-referenced, or part of a cycle;
- an item whose topic is missing;
- a path that escapes the curriculum root or does not exist;
- a missing `check` command when evaluators are declared;
- an evaluator reference with no definition;
- a capability whose declared prompt, hint policy, tool or agent is missing or malformed,
  an agent URL that is not http(s), or an a2a capability naming an undeclared agent;
- a `contracts` entry this dojo does not know.

The loader is static: it does not start a server or fetch a card. Enrollment starts the
MCP server and verifies every declared evaluator tool, and fetches every declared A2A
agent card and verifies the referenced skill. These are the only live checks.

## 6. Versioning

- `format` versions the manifest shape.
- `contracts` versions the request/response contracts; a curriculum with evaluators
  declares `assessment.v1`.
- `engine` is a PEP 440 range over dojo versions.
- A curriculum's own `version` is independent; the engine records it on attempts and
  evidence so a trend can be read against the content that produced it.

## 7. Authoring rules

- `license = "private"` means never publish. Material you do not have the right to
  redistribute belongs in a private curriculum only.
- Never put an API key, a student's attempt log, a workbench file or a debug log in a
  curriculum.
- A curriculum's own evaluators are tested in its repository. dojo guarantees isolation
  and honest reporting, not that someone else's checks are good.
- Authoring is third-party. dojo ships the spec, the example, the SDK and conformance
  tests; it does not generate or repair curricula.

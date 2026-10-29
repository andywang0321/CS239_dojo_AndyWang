# Build a curriculum

A curriculum is a separate repository that supplies a subject to dojo. This guide is the
short path from the bundled example to a working curriculum. The normative details are in
the [Curriculum reference](curriculum-reference.md).

## Start from the example

```bash
cp -r curriculum-kit/example ../my-subject.dojo
cd ../my-subject.dojo
git init
```

The example is deliberately small but complete: two topics, three exercises, a visible
check, a private MCP evaluator, prompts, a hint ladder and an A2A reviewer. Read its
[README](../curriculum-kit/example/README.md) as the executable specification.

## The manifest

Every curriculum starts with `curriculum.toml`:

```toml
[dojo]
format = 1
engine = ">=0.1,<1"
id = "my-subject"          # [a-z][a-z0-9-]*
title = "My Subject"
version = "0.1.0"
source = "https://example.invalid/my-subject"
license = "CC0-1.0"        # or "private" for never-publish material
contracts = ["assessment.v1"]

[display]
topic = "Module"
item = "Exercise"
outline = "Path"
difficulty = ["intro", "core", "advanced"]

[server]
command = ["uv", "run", "--project", ".", "python", "-m", "my_subject.server"]
transport = "stdio"

[[topic]]
id = "basics"
title = "Basics"
summary = "Start here."
prereqs = []

[[item]]
id = "shout"
topic = "basics"
title = "Shout"
difficulty = "intro"
statement = "content/shout/statement.md"
workspace = "content/shout/workspace"
check = ["python", "check.py"]
evaluators = ["tests"]
claims = ["time_complexity"]

[[evaluator]]
id = "tests"
tool = "assess.tests"
assurance = "machine"
required = true
timeout = 30
```

At least one topic and one item are required. Item and topic order is declaration order.
`prereqs` may only name earlier topics. Every path must stay inside the curriculum root.
`retired = true` keeps an item addressable in history but out of the roadmap and queue.

## Content and workspace

```text
content/shout/
├── statement.md
├── workspace/
│   ├── solution.py
│   └── check.py
```

- `statement.md` is rendered as Markdown in the terminal. It is also prepended as a
  docstring to `solution.py` in the materialised workspace.
- `workspace/` is copied into a per-session directory. Multi-file workspaces are normal.
  Caches, `.venv`, `.git` and `node_modules` are skipped.
- `check` runs in the workspace. It is the learner's visible check, not the verdict and
  not evidence. Its output is shown and stored on the session.
- The submission is a snapshot of the workspace. Non-UTF-8 files are skipped and named in
  the result details.

Keep the visible check honest about what it covers. The example's check covers the
examples; its private MCP evaluator adds cases the check deliberately does not cover, so a
solution tailored to the check fails.

## Evaluators over MCP

An evaluator is an MCP tool declared in the manifest. dojo starts `[server].command` at
enrollment, verifies every declared tool exists, starts it again for a submission, and
calls one tool per evaluator with one `assessment.v1` request:

```json
{
  "request": {
    "contract": "assessment.v1",
    "curriculum": "my-subject",
    "item": "shout",
    "files": [{"path": "solution.py", "content": "..."}],
    "claims": {"time_complexity": "O(n)"}
  }
}
```

The tool returns a structured result:

```json
{
  "contract": "assessment.v1",
  "outcome": "pass",
  "score": 1.0,
  "summary": "5/5 cases passed",
  "details": {"cases": [{"args": ["dojo"], "ok": true}]}
}
```

`outcome` is `pass`, `fail`, `partial`, `error` or `unresolved`. `score` is optional in
`0..1`; `details` is free-form JSON shown with the evidence.

The evaluator declaration owns the **assurance** claim (`machine`, `measured`, `judged` or
`self`) and whether a failure is `required`. The tool result cannot upgrade its own
assurance. A timeout, tool error or malformed result becomes `error` evidence for that
evaluator; a required error leaves the submission ungraded.

The curriculum owns its runtime and dependencies. dojo runs the command; it does not
install packages for you. Keep private cases, oracles and references inside the server's
tree, never in `content/` and never in a prompt.

## Prompts, hints and reflection

A curriculum can declare any of the five capabilities:

```toml
[capabilities.assist]
impl = "llm"
prompt = "prompts/tutor.md"
model = "tutor"
hint_policy = "policies/hints.toml"

[capabilities.instruct]
impl = "llm"
prompt = "prompts/teacher.md"
model = "teacher"

[capabilities.audit]
impl = "llm"
prompt = "prompts/leak.md"
model = "auditor"

[capabilities.review]
impl = "llm"
prompt = "prompts/reviewer.md"
model = "reviewer"

[capabilities.discuss]
impl = "llm"
prompt = "prompts/discussion.md"
model = "reviewer"
```

- `assist` is the in-solve tutor. It sees the statement, current files, visible check
  output, prior turns and hint level; it never sees evidence or hidden tests.
- `instruct` is the teacher. It sees the topic and learner summary, never the item.
- `review` is the post-solve reviewer. Its `ReviewResult` is advisory.
- `audit` guards the tutor's output. A malformed audit withholds the answer.
- `discuss` is the post-solve reviewer conversation. It is optional; dojo has a generic
  fallback prompt.

The prompt file is the system prompt; dojo builds the typed context. A curriculum never
receives the learner's history or hidden assessment material. The model key is a key in
the user's `[models]`, never a vendor model name.

A hint policy is ordered least-to-most revealing:

```toml
reset_markers = ["stuck", "no idea"]

[[level]]
name = "articulate"
may = "Ask what they have tried and where they are stuck."

[[level]]
name = "conceptual nudge"
may = "Name an invariant; do not name a technique or write code."
```

Do not describe an answer, hidden test or reference solution in a hint.

Add `[[reflection]]` for post-solve claims:

```toml
[[reflection]]
id = "time_complexity"
prompt = "What is the time complexity? State the Big-O bound and justify it."

[[reflection]]
id = "space_complexity"
prompt = "What is the space complexity? State the Big-O bound and justify it."
```

The answers become the attempt's claims, go to the evaluators and reviewer, and are kept
with the attempt. An empty answer is recorded as empty.

## A reviewer over A2A

For a real review agent, declare an A2A agent and point `review` at it:

```toml
[agents.reviewer]
url = "http://127.0.0.1:8766/"
command = ["uv", "run", "--project", ".", "python", "-m", "my_subject.reviewer"]

[capabilities.review]
impl = "a2a"
agent = "reviewer"
skill = "review"
```

`command` is optional. With it, dojo probes the card and starts the command in the
curriculum root when nothing is serving; it stops the process it started on exit. Without
it, the agent must already be running. Enrollment fetches
`/.well-known/agent-card.json` and verifies the declared skill.

The wire is one `review.v1` request and one `ReviewResult` response. The agent sees the
statement, submitted files, evidence, grade and claims; it never sees hidden tests, a
reference solution or history. Keep the review advisory: dojo applies the grade before the
review is requested and never lets the review change it.

The reference implementation is
[`curriculum-kit/a2a-reviewer/`](../curriculum-kit/a2a-reviewer/). Start there for the
card, JSON-RPC transport and executor; replace the review body with your own.

## Validate and test

dojo's loader is strict. It reports every problem it finds, including unknown keys,
duplicate ids, bad paths, forward or cyclic prerequisites, missing tools and missing agent
skills.

```bash
dojo enroll ./my-subject.dojo
```

Enrollment starts the MCP server and verifies every declared tool; it also starts and
probes every declared A2A agent. Keep the curriculum's own tests in its repository. At a
minimum, test:

- the manifest loads and every referenced path exists;
- every evaluator tool returns valid `assessment.v1` results for pass, fail and error;
- the visible check and the hidden cases are not the same set;
- a wrong or missing claim does not change the grade;
- no private material appears in a prompt or workspace.

The example includes these patterns. See its
[README](../curriculum-kit/example/README.md) and the
[Curriculum reference](curriculum-reference.md) for the exact fields, validation rules and
versioning.

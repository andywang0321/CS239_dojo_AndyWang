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

The manifest declares all four phase-3 capabilities, each `impl = "llm"`:

| capability | file | role |
|---|---|---|
| `assist` | `prompts/tutor.md` | in-solve tutor, constrained by `policies/hints.toml` |
| `audit` | `prompts/leak.md` | leak auditor; a malformed verdict withholds the answer |
| `instruct` | `prompts/teacher.md` | topic teacher in the `learn>` loop; never sees the exercise |
| `review` | `prompts/reviewer.md` | post-solve JSON review, stored and advisory |

The prompts are subject-specific (Python, strings, loops and collections) and deliberately
say nothing about these exercises' private cases or solutions. The hint ladder in
`policies/hints.toml` runs from `articulate` to `pseudocode`; the engine appends the
current level to the tutor prompt and sends the same level text to the auditor. The
teacher gets the curriculum title, the topic and a compact learner summary, never the item
statement, id, files or evidence. The reviewer sees the submitted files, evidence, grade
and claims only after the attempt is recorded; its review never changes the grade.

With no provider key, `dojo` still starts, checks and submits; only an agent call reports
the missing key. To see the whole loop offline, set the mock provider in
`~/.config/dojo/settings.toml` (or your `$DOJO_CONFIG_DIR`):

```toml
[llm]
provider = "mock"
```

Then `dojo`, ask a question, run `learn`, answer the teacher, type `practice`, `check` and
`submit`. The mock answers deterministically and records real `ai_calls` rows.

## Using it

```bash
dojo enroll ./curriculum-kit/example
dojo                 # start the practice session
dojo progress
```

The evaluator contract is documented in `docs/curriculum-contract.md`; the executable
result models are `src/dojo/protocol/contracts.py`.

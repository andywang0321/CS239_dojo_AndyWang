# dojo

A local practice engine for spaced repetition and personalized multi-agent tutoring.

dojo supplies the learner: FSRS scheduling, sessions, evidence, agents and the terminal
interface. A **curriculum** supplies the subject — content, evaluation, measurement,
prompts and policy — as a separate repository.

> **Status: phase 4 complete (the A2A reviewer).** The LLM tutor, teacher, reviewer and
> leak auditor work; the post-solve review can also run on a remote A2A agent, and the kit
> ships a reference reviewer. Phase 5 is the NeetCode curriculum. The old engine in
> `../dojo` is the reference; this checkout is the rebuild.

## Commands

```
dojo                            start or resume the daily practice session
dojo progress [curriculum]      roadmap and progress
dojo history [--limit N]        past sessions
dojo curricula                  enrolled curricula
dojo enroll <source>            install, validate, probe the MCP server/agent cards and enroll
dojo unenroll <curriculum>      pause an enrollment; history stays
dojo settings                   open the config file in your editor
```

Inside a session:

```
open       open the workspace in your editor
check      run the item's visible check command
submit     assess the workspace, record the attempt and end the session
learn      hand the topic to the teacher; `practice` comes back
quit       abandon the session; nothing is recorded
statement  print the statement again
help       the command list
```

Any other text is a tutor question at the current hint level. The tutor never sees the
evidence or hidden tests, and every answer is leak-audited before it is shown: a blocked
answer, a malformed verdict or an unavailable auditor withholds it and leaves the level
where it was. `learn` opens the topic teacher, which never sees the item statement;
`practice` abandons the detour and starts a fresh session. After a submission the
reviewer's advisory critique is stored; it comes from the engine's LLM or a declared A2A
agent and never changes the grade.

`submit` snapshots the workspace, calls the curriculum's MCP evaluator tools, records the
evidence, computes the default grade, updates the FSRS card, and writes the attempt. A
failing or unresolved submission is recorded without creating a card; the item stays in
the queue. A due card is served as a re-solve warm-up and reviews the card.

## The model gateway

The LLM capabilities (tutor, teacher, the fallback reviewer and auditor) run on DeepSeek,
OpenAI, Anthropic or the offline mock. Configure the provider in `dojo settings`:

```toml
[llm]
provider = "deepseek"          # deepseek | openai | anthropic | mock
model = "deepseek-chat"
# base_url = "http://localhost:11434/v1"   # any OpenAI-compatible server
# the mock provider needs neither key nor base_url

[models]
tutor = "deepseek-chat"
teacher = "deepseek-chat"
reviewer = "deepseek-chat"
auditor = "deepseek-chat"
```

Keys come from `DEEPSEEK_API_KEY`, `OPENAI_API_KEY` or `ANTHROPIC_API_KEY`; they never
enter the settings file. A missing key never blocks `dojo`, `check` or `submit`: the
agents report that they are unavailable, and the practice loop continues. The example
curriculum ships the tutor/teacher/leak/reviewer prompts and an ordered hint policy; a
curriculum can omit them and get the engine's generic defaults.

## The A2A reviewer

The post-solve review can come from a remote A2A agent. Declare the agent and the
capability:

```toml
[agents.reviewer]
url = "http://127.0.0.1:8765/"

[capabilities.review]
impl = "a2a"
agent = "reviewer"
skill = "review"
```

Enrollment fetches the card at `/.well-known/agent-card.json` and checks the skill; a
missing card or skill fails enrollment and keeps the installed files. After submit, dojo
sends one `review.v1` JSON message and stores the returned `ReviewResult` with
`provider = "a2a"` provenance (`agent/skill`, request SHA-256, latency). The review is
advisory. A stopped agent leaves the attempt, grade and card intact and prints
`review unavailable`.

The reference agent ships in the kit:

```bash
cd curriculum-kit/a2a-reviewer
uv sync
uv run python server.py     # card at http://127.0.0.1:8765/.well-known/agent-card.json
```

The example's review is A2A; `prompts/reviewer.md` plus `impl = "llm"` remain the LLM
fallback. The agent sees the statement, submitted files, evidence, grade and claims — never
hidden tests, a reference solution or the student's history.

## Development

Requires `uv >= 0.13` and Python 3.15.

```bash
uv sync
uv run pytest
uv run ruff check src tests
uv run ruff format --check src tests
uv run ty check src tests
uv run dojo --help
```

The design is in [`docs/design.md`](docs/design.md), the curriculum format in
[`docs/curriculum-contract.md`](docs/curriculum-contract.md), the current phase in
[`docs/phase-4.md`](docs/phase-4.md), and phases 3, 2 and 1 in
[`docs/phase-3.md`](docs/phase-3.md), [`docs/phase-2.md`](docs/phase-2.md) and
[`docs/phase-1.md`](docs/phase-1.md). Start from
[`curriculum-kit/example/`](curriculum-kit/example/) if you are writing a curriculum; it
ships a real MCP evaluator server, private cases, agent prompts and an A2A review, with
[`curriculum-kit/a2a-reviewer/`](curriculum-kit/a2a-reviewer/) as the reference agent.

## What lives where

```
src/dojo/domain/     pure domain: vocabulary, FSRS, evidence, progress, hints, tasks
src/dojo/app/        use cases and ports; the agent runtime (app/ai/)
src/dojo/protocol/   the manifest, assessment.v1, review.v1, review/audit contracts
src/dojo/adapters/   sqlite, installer, MCP, A2A, model gateway, workspace, editor
src/dojo/runtime/    config, composition root, CLI and the session/tutor/teacher loop
src/dojo/ui/         terminal views
curriculum-kit/      the example, its MCP server/prompts, the reference A2A agent and the kit
```

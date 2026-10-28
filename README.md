# dojo

A local practice engine for spaced repetition and personalized multi-agent tutoring.

dojo supplies the learner: FSRS scheduling, sessions, evidence, agents and the terminal
interface. A **curriculum** supplies the subject — content, evaluation, measurement,
prompts and policy — as a separate repository, named `<curriculum-id>.dojo` (the new
NeetCode curriculum is `neetcode-150.dojo`).

> **Status: phase 5 complete; pre-cutover setup and credentials complete.** The engine
> (phases 1-4) and the private curriculum `neetcode-150.dojo` (phase 5) are complete:
> 18 patterns, 157 items, the private evaluator server, the A2A reviewer, the prompts/hints
> and the manual runbook. The P6 pre-cutover work unified the provider, `DOJO_API_KEY`,
> `settings.toml` and the editor, and added the TTY-only first-run setup; the NeetCode
> reviewer now reads the same config and key. Phase 6 is the cutover. The old engine in
> `../dojo` is the reference; this checkout is the rebuild.

## Commands

```
dojo [--no-setup]               start or resume the daily practice session
dojo progress [curriculum]      roadmap and progress
dojo history [N|all]            past attempts (default: last 5)
dojo show <n>                   one past attempt: solution, review, conversation
dojo curricula                  enrolled curricula
dojo enroll <source>            install, validate, probe the MCP server/agent cards and enroll
dojo unenroll <curriculum>      pause an enrollment; history stays
dojo settings                   open the config file in your editor
```

`dojo settings` and `open` launch `[editor].command` from settings; export `DOJO_EDITOR`
to override it for one shell. `$EDITOR` and `$VISUAL` are not read.

## The first run

The first `dojo` command in a terminal is a TTY-only setup wizard. It asks for the
provider (deepseek, openai, anthropic or mock), an optional base URL, the provider's
default model, an optional editor command and the single `DOJO_API_KEY` (mock needs no
key), in that order. The wizard validates the key with one tiny request to the selected
model, writes `settings.toml` atomically, and adds the key to your shell rc (`~/.zshrc`,
`~/.bashrc` or `~/.config/fish/config.fish`) in a marked block, backing an existing rc up
on the first edit. It then exits with `setup complete; close this terminal and open a
new one`; the command you typed does not continue. Re-running the key step only rewrites
dojo's marked block, so the rc edit is idempotent. There is no username and no
per-provider key.

Once the settings file exists with a live provider, the wizard appears only when
`DOJO_API_KEY` is missing; it then asks for the key alone and leaves the settings file
unchanged. A malformed file is left alone, and `dojo settings` opens it for repair instead
of overwriting it. Outside a terminal the wizard never prompts. `--no-setup` or
`DOJO_NO_SETUP=1` skips the wizard; if the config or key is missing the command fails with
an actionable message rather than guessing defaults. `--help` and `--version` never start
the wizard.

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

After `submit`, and before assessment, dojo asks the curriculum's `[[reflection]]`
questions (for NeetCode: time and space complexity with a justification) and stores the
answers as the attempt's claims. The reviewer receives those claims and may point out a
wrong or unjustified bound; the grade still comes from the evidence. Then `submit`
snapshots the workspace, calls the curriculum's MCP evaluator tools, records the evidence,
computes the default grade, updates the FSRS card, and writes the attempt. A failing or
unresolved submission is recorded without creating a card; the item stays in the queue. A
due card is served as a re-solve warm-up and reviews the card.

After a submit, the session does not end: it enters the reviewer discussion. Ask the
reviewer follow-ups about the code, evidence and complexity; `polish` returns to the
editor with the reviewer as the agent (no hint ladder, no leak audit), and `submit` returns
to the discussion with a new attempt. `done` completes the session. The whole conversation,
every attempt and snapshots of the working solution (at session start, submit, polish, and
before every solve/polish question) are saved. `dojo history` lists attempts with numbers;
`dojo show 1` shows the most recent attempt, including its solution, review, conversation
and snapshot timeline.

## The model gateway

The LLM capabilities (tutor, teacher, the fallback reviewer and auditor) run on DeepSeek,
OpenAI, Anthropic or the offline mock. One provider serves the whole engine and every
curriculum; choose it in the first-run setup or `dojo settings`:

```toml
[llm]
provider = "deepseek"          # deepseek | openai | anthropic | mock
model = "deepseek-chat"        # defaults: deepseek-chat, gpt-4.1-mini,
                               # claude-sonnet-4-5, mock
# base_url = "http://localhost:11434/v1"   # any OpenAI-compatible server
# the mock provider needs neither key nor base_url

# Optional per-role overrides; each falls back to [llm].model.
[models]
# tutor = "deepseek-chat"
```

The only key is `DOJO_API_KEY`; whose key it is follows the global provider. The first-run
setup exports it in your shell rc, and it never enters the settings file or is forwarded
to a curriculum's MCP server. The setup check stops the CLI when a live provider has no
key. If the gateway still cannot be built (for example, an unknown provider), the session
starts anyway: the agents report that they are unavailable, and `check`/`submit` continue.
Choose the mock provider to work offline. The example curriculum ships the
tutor/teacher/leak/reviewer prompts and an ordered hint policy; a curriculum can omit them
and get the engine's generic defaults.

Per-curriculum settings live in the same file. dojo preserves `[curricula.<id>]` tables
without interpreting them, and the curriculum's own A2A reviewer reads them read-only:

```toml
[curricula."neetcode-150".reviewer]
model = "deepseek-reasoner"    # optional; falls back to [llm].model
```

## The A2A reviewer

The post-solve review can come from a remote A2A agent. Declare the agent and the
capability:

```toml
[agents.reviewer]
url = "http://127.0.0.1:8765/"
command = ["uv", "run", "--project", ".", "python", "-m", "reviewer.server"]

[capabilities.review]
impl = "a2a"
agent = "reviewer"
skill = "review"
```

`command` is optional: when present, dojo starts it in the curriculum root if the card is
not already reachable, and stops it when dojo exits. This is the only reviewer entrypoint:
the user runs `dojo`, never a second server. Dojo also opens the editor only on `open`,
puts the statement at the top of `solution.py`, hides the visible check under `.dojo/`,
renders reviews as Markdown and shows progress as a compact tree. Enrollment fetches the card at
`/.well-known/agent-card.json` and checks the skill; a missing card or skill fails
enrollment and keeps the installed files. After submit, dojo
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

The NeetCode 150 reviewer uses the same one config and key as the engine, read-only. It
reads `$DOJO_CONFIG_DIR/settings.toml`; with `DOJO_CONFIG_DIR` unset, the engine's default
is `$XDG_CONFIG_HOME/dojo/settings.toml` (`~/.config/dojo/settings.toml`). It takes the
provider, model and base URL from `[llm]`, the optional review model from
`[curricula."neetcode-150".reviewer].model`, and the single `DOJO_API_KEY`. It reads no
provider-specific key variable and never writes the settings file. With no key, no
settings file, `provider = "mock"` or a file it cannot parse, it serves the deterministic
review and makes no network call.

The example's review is A2A; `prompts/reviewer.md` plus `impl = "llm"` remain the LLM
fallback. The NeetCode curriculum in `../neetcode-150.dojo` uses its own reviewer over
the same wire and the same settings file and key. The agent sees the statement, submitted
files, evidence, grade and claims — never hidden tests, a reference solution or the
student's history.

## Development

Requires `uv >= 0.13` and Python 3.15. The engine suite is 593 offline tests.

```bash
uv sync
uv run pytest
uv run ruff check src tests
uv run ruff format --check src tests
uv run ty check src tests
uv run dojo --help
```

The design is in [`docs/design.md`](docs/design.md), the curriculum format in
[`docs/curriculum-contract.md`](docs/curriculum-contract.md), the phase-5 record (with
the pre-cutover setup section) in [`docs/phase-5.md`](docs/phase-5.md), and phases 4, 3,
2 and 1 in [`docs/phase-4.md`](docs/phase-4.md),
[`docs/phase-3.md`](docs/phase-3.md), [`docs/phase-2.md`](docs/phase-2.md) and
[`docs/phase-1.md`](docs/phase-1.md). Start from
[`curriculum-kit/example/`](curriculum-kit/example/) if you are writing a curriculum; it
ships a real MCP evaluator server, private cases, agent prompts and an A2A review, with
[`curriculum-kit/a2a-reviewer/`](curriculum-kit/a2a-reviewer/) as the reference agent.
The full NeetCode curriculum lives in `../neetcode-150.dojo`; its manual end-to-end
runbook is [`../neetcode-150.dojo/docs/runbook.md`](../neetcode-150.dojo/docs/runbook.md),
the gate for the phase-6 cutover.

## What lives where

```
src/dojo/domain/     pure domain: vocabulary, FSRS, evidence, progress, hints, tasks
src/dojo/app/        use cases and ports; the agent runtime (app/ai/)
src/dojo/protocol/   the manifest, assessment.v1, review.v1, review/audit contracts
src/dojo/adapters/   sqlite, installer, MCP, A2A, model gateway, workspace, editor
src/dojo/runtime/    config, composition root, CLI and the session/tutor/teacher loop
src/dojo/ui/         terminal views
curriculum-kit/      the example, its MCP server/prompts, the reference A2A agent and the kit
../neetcode-150.dojo  the private NeetCode 150 curriculum (a separate repository)
```

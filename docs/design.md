# dojo — design

Status: approved 2026-10-27. Phases 1-5 are complete; the P6 pre-cutover setup and
credentials work is complete. Phase 6 (the cutover) is next. This document is the reference
the phase plans and subagent briefs build on.

## 1. What dojo is

dojo is a local practice engine built on three claims:

1. **Spaced repetition.** FSRS schedules what you actually practised.
2. **Evidence.** An attempt carries evidence of a known kind and strength; only that
   evidence moves the schedule, and "unresolved" is a first-class outcome.
3. **Personalized multi-agent tutoring.** A tutor that guides and never solves, a teacher
   for topics you have not met, a reviewer that critiques what you wrote, and a leak
   auditor that guards the boundary between them.

A curriculum supplies the subject: content, evaluation, measurement, prompts and
policy. dojo supplies the learner: scheduling, sessions, evidence, agents and the
interface. **If it needs to know the subject, it is the curriculum's; if it needs to know
the learner, it is dojo's.**

## 2. The boundary

A curriculum is a **process**, not an imported Python package:

```
curriculum/
  curriculum.toml        # identity, topics, items, evaluators, capabilities
  content/               # statements, workspace templates, visible checks
  server/                # the MCP tool server (any language)
  agent/                 # optional A2A agent server (any language)
```

dojo never imports curriculum code. It reads only manifest-declared student-visible
files, calls tools over **MCP**, and calls agents over **A2A**. This gives polyglot
curricula, independent dependencies, crash isolation, and a real boundary instead of an
import-graph promise.

| concern | dojo | curriculum |
|---|---|---|
| identity, enrollment, catalog | owns | declares |
| scheduling, due queue, daily budget | owns | declares order and prerequisites |
| session state machine, workspace lifecycle | owns | supplies files and commands |
| evaluation orchestration, evidence ledger | owns | implements evaluators |
| measurement | records and displays the claim | decides what and how to measure |
| prompts, rubrics, hint policy | runs and guards | supplies |
| model gateway, budgets, provenance | owns | may supply A2A agents / MCP tools |
| terminal, editor invocation, history | owns | display words |
| SQLite schema, migrations | owns | no access |

The editor stays in dojo: `dojo` opens the workspace with `[editor].command` from
settings, and `DOJO_EDITOR` overrides it for one shell. `$EDITOR` and `$VISUAL` are not
read. dojo does not generate IDE-specific configuration.

## 3. The command surface

Eight commands, and nothing else:

| command | purpose |
|---|---|
| `dojo` | the sole daily entrypoint |
| `dojo progress [curriculum]` | roadmap and progress |
| `dojo history [N|all]` | past attempts, newest first, default five |
| `dojo show <n>` | one past attempt: solution, evidence, review, conversation |
| `dojo curricula` | enrolled curricula |
| `dojo enroll <github-repo-link-or-path>` | install + validate + enroll |
| `dojo unenroll <curriculum>` | pause an enrollment; history stays |
| `dojo settings` | open the config file in the editor |

`dojo progress` uses the active curriculum (set by `enroll`, stored in settings) unless
one is named. Enrolling a curriculum makes it active when no other is active.

The first `dojo` command in a terminal runs a setup wizard before any command, then exits
so the next command starts in a shell that has the key. It asks for the provider, an
optional base URL, the provider's default model, an optional editor command and the single
`DOJO_API_KEY` (not for mock). It validates the key with one tiny model call, writes
`settings.toml` atomically and adds the key to the shell rc in a marked block after backing
an existing file up once. When the settings file exists with a live provider but the key
is missing, setup asks for the key alone and leaves the file unchanged. Setup is TTY-only
and never prompts outside a terminal. `--no-setup` and `DOJO_NO_SETUP` skip it; without a
usable config or key the command fails instead of guessing. `--help` and `--version` never
run setup, and a malformed config is left to `dojo settings` rather than overwritten.

## 4. Domain model

The only subject-agnostic nouns:

```
curriculum → topic → item → attempt → evidence → card
```

- **Curriculum**: id, title, version, source, license, root, manifest hash, topics,
  items, evaluators, display words, server, capabilities, aliases.
- **Topic**: id, title, summary, prerequisites, position.
- **Item**: id, topic, title, difficulty, position, external id, retired flag, statement
  path, workspace path, check command, evaluator ids, claims.
- **Card**: one per `(curriculum, item)`, holding FSRS state (`stability`, `difficulty`,
  `reps`, `lapses`, `due_at`, `last_review_at`).
- **Session**: one per practice run; phase (`solving`, `post_solve`, `learning`) and
  status. A session with no submitted attempt records nothing.
- **Attempt**: exists iff the student submitted. Carries files, claims, duration, hint
  count, grade, outcome.
- **Evidence**: evaluator id, assurance (`machine`, `measured`, `judged`, `self`),
  outcome (`pass`, `fail`, `partial`, `error`, `unresolved`), score, summary, details.

Single user, one SQLite database. No users table. History may be discarded; the schema is
designed fresh rather than migrated from the old engine.

## 5. Agent model

### 5.1 Abstract capabilities

A capability is a versioned request/response contract with a context view, a budget and a
guard policy. A curriculum maps its concrete agents onto capabilities; dojo routes and
invokes them.

| capability | request | may see | typical implementation |
|---|---|---|---|
| `assess` | submission, claims, item | assessment material | MCP tool |
| `assist` | statement, student view, conversation, hint level | no evidence or assessment | declarative LLM |
| `discuss` | post-solve submission, evidence, review | solutions allowed | LLM or A2A |
| `instruct` | topic, learner summary, conversation | no item statement | declarative LLM |
| `review` | submission, evidence, claims, grade | post-solve material | LLM or A2A |
| `audit` | candidate answer, hint policy, statement | no reference | cheap LLM + rules |
| `variant` | item, history | task data | MCP tool |
| `grade` | evidence, item, claims | all evidence | dojo default or MCP tool |

### 5.2 Three implementation kinds

| kind | who runs it | boundary | use when |
|---|---|---|---|
| declarative LLM | dojo | prompt + context builder + guard | dojo controls the context and the invariant |
| MCP tool | curriculum | stdio process, JSON Schema | deterministic evaluation, variants, grading |
| A2A agent | curriculum or remote | HTTP, agent card, skills | a real agent with its own tools/model/loop |

This is an implementation ladder, not a menu of equals. Start with a manifest and MCP
tools; add a declarative prompt; escalate to A2A only when the capability genuinely needs
its own loop, tools, model or deployment. Built-in agents are tool-free: their value is
context control.

### 5.3 NeetCode-150 roster (phase 5)

| role | kind | produces |
|---|---|---|
| solution checker | MCP | machine evidence from cases/oracle |
| complexity profiler | MCP | measured evidence against a reference |
| linter/style auditor | MCP | machine evidence |
| oracle auditor | MCP | independent machine evidence |
| in-solve tutor | declarative LLM | hint at the allowed level |
| leak auditor | declarative LLM | allow / revise / block |
| concept teacher | declarative LLM | lesson or answer |
| post-solve reviewer | A2A | structured critique |
| warm-up variant | MCP | task spec |
| grade policy | MCP or dojo default | grade 1–4 + rationale |

One real A2A agent is enough to exercise the protocol. Deterministic tools are not agents,
and built-in agents are not A2A. dojo is the hub; agents do not talk directly to each
other, which is what keeps context, cost and leakage auditable.

### 5.4 Never-solve

Three structural guarantees replace the old import-graph test:

1. dojo reads only manifest-declared student-visible files;
2. in-solve context types contain no evidence or assessment fields;
3. assessment tools are outside every in-solve agent's tool scope, and outputs are
   audited.

An A2A agent is trusted code. dojo guarantees what it sends, not what the agent knows;
the leak auditor covers the output, and a post-solve agent may see solutions because the
boundary has already lifted.

## 6. Functional architecture

```
pure domain     types, FSRS, evidence, grading, progress, plans
      ▲
app use cases   enroll, study, assess, talk, learn; ports only
      ▲
adapters        sqlite, llm providers, mcp, a2a, workspace, editor, terminal
      ▲
runtime         config, composition root, CLI, process lifecycle
```

- Domain modules import no IO modules. A purity test enforces this.
- The app layer depends on `Protocol` ports, not concrete adapters.
- The runtime is the only place that constructs adapters.
- Session actions use a plan/execute split for multi-effect actions:
  `plan_submit(state) -> SubmitPlan`, then the shell executes, then
  `apply_submission(state, results) -> Session`.
- Expected outcomes are values; exceptions are for the exceptional.
- No effect monad, no one-use helpers. A function earns its existence by being reused or
  by marking a real boundary.
- `lazy import` / `lazy from` is used at module level for heavy optional dependencies
  (protocol SDKs, LLM providers, rich, prompt_toolkit). Not for domain types, not for
  names used in `isinstance`, not inside functions or `try` blocks (PEP 810 restricts
  it to module level).

## 7. Agent runtime

### 7.1 One config and one key

dojo has one provider, one `DOJO_API_KEY` and one `settings.toml` under `DOJO_CONFIG_DIR`
for the whole engine and every curriculum. The file holds `[llm]` (`provider`, `model`,
optional `base_url`), `[models]` (optional per-role overrides), `[editor]` (`command`,
overridden for one shell by `DOJO_EDITOR`) and `[curricula.<id>]` tables that dojo
preserves without interpreting; the curriculum's own A2A reviewer reads its table. The key
comes from the environment and never from the file. There is no username and no
per-provider key.

The first-run setup (section 3) writes the file atomically, exports the key in a marked
shell-rc block after backing the rc up, and asks only for the key when the file exists but
the key does not. It leaves the file unchanged in the key-only case. `--no-setup` and
`DOJO_NO_SETUP` skip it.

An `[agents.<id>]` declaration may include a `command`; dojo probes the agent card and
starts that command in the curriculum root when the card is missing, then stops the
process group it started when dojo exits. A manual server is left alone. This makes `dojo`
the only entrypoint for the reviewer as well as the engine.

The NeetCode reviewer reads the same file and key read-only: `[llm]` selects the provider,
model and host, `[curricula."neetcode-150".reviewer].model` overrides the model for the
review prose, and no provider-specific key is read. No key, no file, `provider = "mock"`
or an unparseable file keeps the deterministic review. A remote A2A agent may still have
its own configuration; dojo reports what it sent and the agent reports its own provenance.

### 7.2 The gateway and built-in agents

dojo owns the model gateway: one global provider selection, the single `DOJO_API_KEY`
from the environment, optional per-role model overrides over the provider's default model,
timeouts, one retry, token/latency provenance, and a mock backend. Curricula never see a
key.

Built-in agents are prompt-assembled, not tool-calling loops. The tutor and teacher see
the context dojo chooses; the reviewer gets the submission and evidence. If a capability
later needs tools, add a tool loop then, not now.

### 7.3 The terminal surface

Every command output is a rounded panel; the statement, check output, evidence, review,
progress, history, curricula, enroll/settings results and errors all use the same frame.
The `dojo>` and `learn>` prompts are bold cyan, and the available commands are one dim
dot-separated line, not a list. Agent answers (tutor, teacher, reviewer) are Markdown
rendered in a panel so bullets and code wrap. `progress` is a compact tree: every topic
has one line with a done/total count and a lock reason, the current topic expands to its
items, and a final `Next up` line names the item and pattern.

The inverse Q&A (dojo asks, the student answers) is the curriculum's `[[reflection]]`
block. After `submit` and before assessment, dojo asks each declared question in a panel
and stores the answers as the attempt's claims. The claims travel to the assessors and
the reviewer, which may point out a wrong or unjustified complexity; the grade is still
the evidence's.

A session has three modes. It starts in **solve** with the tutor. `submit` records the
attempt and enters **discussion**: the `discuss` capability (the reviewer in
conversation) answers follow-ups, with no hint ladder and no leak audit. `polish` returns
to the editor with the same reviewer agent; `submit` records a new attempt and returns to
discussion; `done` completes the session. The discussion, every attempt, and solution
snapshots (session start, submit, polish, and before every solve/polish question) are
persisted. `dojo history [N|all]` lists numbered attempts (default five); `dojo show <n>`
reads attempt n from the newest, with its solution, evidence, claims, review, conversation
and snapshot timeline.

`dojo` never opens the editor at startup. `open` opens `solution.py`; the statement is
prepended to that file as a docstring. The visible check program is moved to `.dojo/` when
the workspace is materialised, run from there, and excluded from the submission snapshot,
so the student sees the exercise and not the harness.

## 8. Data

One SQLite database under `DOJO_DATA_DIR` (default `~/.local/share/dojo`). Tables:
`curricula`, `topics`, `items`, `evaluators`, `cards`, `sessions`, `attempts`,
`attempt_files`, `evidence`, `reviews`. Additive migrations with `PRAGMA user_version`.
The installed curriculum files live under `DOJO_CURRICULA_DIR`; settings live under
`DOJO_CONFIG_DIR` (default `~/.config/dojo/settings.toml`).

Installed curricula are clones (git source) or symlinks (local source). Un-enrolling is a
flag, never a delete. Catalog rows are never deleted on re-enrollment: missing items are
marked not present so history stays addressable.

## 9. Non-goals for the rebuild

- No curriculum authoring, curation or generation in the engine. The kit ships the spec,
  the example, the SDK and conformance tests.
- No engine-owned judge, measurement framework, linter, workbench renderer or IDE config.
- No multi-user support. One learner, one database.
- No auto-update of the engine.
- No remote curricula in the first milestones (the protocols make it possible later).
- No agent mesh. dojo mediates every hand-off.

## 10. Phase plan

| phase | deliverable |
|---|---|
| 1 | bookkeeper: repo, domain, FSRS, manifest, SQLite, enrollment, the command surface |
| 2 | scripted practice loop: workspace, check, submit, MCP evaluator, evidence, scheduling |
| 3 | built-in agents: LLM gateway, tutor, teacher, auditor, reviewer, hint levels |
| 4 | A2A: client/launcher, agent card, NeetCode reviewer server |
| 5 | NeetCode-150 port: content, judge, measure, lint, prompts, hints |
| P6 pre-cutover | one provider/key/settings, `[curricula.<id>]`, `DOJO_EDITOR`, first-run setup; the reviewer reads the same config |
| P7 polish | `dojo` starts declared A2A agents; editor only on `open`; statement in `solution.py`; hidden check; rounded panels; Markdown reviews; compact progress |
| 6 | cutover: docs, parity checks, rename, force push, rollback window |

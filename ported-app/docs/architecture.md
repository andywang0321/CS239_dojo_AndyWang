# Architecture

dojo is a local-first practice engine. Its job is to know the **learner**; the
**curriculum** knows the subject. The boundary between them is the central design
decision.

## Three claims

1. **Spaced repetition.** FSRS schedules what you actually practised.
2. **Evidence.** An attempt carries evidence of a known kind and strength; only that
   evidence moves the schedule, and `unresolved` is a first-class outcome.
3. **Personalized agents.** A tutor that guides and never solves, a teacher for unfamiliar
   topics, a reviewer that critiques what you wrote, and a leak auditor that guards the
   boundary between them.

## The boundary

A curriculum is a **process**, not an imported package:

```text
my-subject.dojo/
  curriculum.toml       # manifest
  content/              # statements, workspace templates, visible checks
  server/               # MCP evaluator tools (any language)
  agent/                # optional A2A reviewer (any language)
```

dojo reads only manifest-declared student-visible files, calls evaluator tools over
**MCP**, and calls agents over **A2A**. It never imports curriculum code. This gives
polyglot curricula, independent dependencies, crash isolation and a real privacy boundary.

| concern | dojo | curriculum |
|---|---|---|
| identity, enrollment, catalog | owns | declares |
| scheduling, due queue | owns | declares order and prerequisites |
| sessions and workspace lifecycle | owns | supplies template/check |
| evaluation orchestration | owns | implements tools |
| evidence and cards | owns | declares assurance/requirements |
| prompts, hints, rubrics | runs and guards | supplies |
| model gateway, budgets, provenance | owns | may supply A2A agents |
| terminal, editor, history | owns | display words |
| SQLite schema | owns | no access |

## The command surface

```
dojo                       daily entrypoint
dojo progress [id]         roadmap and progress
dojo history [N|all]       past attempts
dojo show <n>              one attempt, with solution, review and conversation
dojo curricula             installed/enrolled curricula
dojo enroll <source>       install, validate, probe and enroll
dojo unenroll <id>         pause an enrollment; history stays
dojo settings              edit the config
```

`dojo` starts or resumes the session. A session has three modes: **solve** with the tutor,
**discussion** with the reviewer after submit, and **polish** to revise and resubmit. The
session ends with `done`; `quit` abandons an unsubmitted solve.

## Domain model

The subject-agnostic nouns:

```
curriculum → topic → item → attempt → evidence → card
```

- **Card**: one per `(curriculum, item)`, with FSRS stability, difficulty, reps, lapses
  and due date.
- **Session**: one practice run; phase, status, mode and workspace.
- **Attempt**: exists only after a submit; files, claims, duration, hint count, grade and
  outcome.
- **Evidence**: evaluator id, assurance (`machine`, `measured`, `judged`, `self`), outcome,
  score, summary and details.
- **Snapshot**: the working solution at a stage or before a question.

One learner, one SQLite database, no users table. History is local and optional; the
schema migrates additively with `PRAGMA user_version`.

## Capabilities and agents

A capability is a versioned request/response contract with a context view and a budget.
dojo routes capabilities to implementations:

| capability | sees | implementation |
|---|---|---|
| `assist` | statement, files, visible check, tutor turns, hint level | declarative LLM |
| `instruct` | topic, learner summary, conversation | declarative LLM |
| `review` | submission, evidence, claims, grade | LLM or A2A |
| `discuss` | submission, evidence, review, conversation | LLM (A2A later) |
| `audit` | candidate answer, hint policy, statement | cheap LLM + rules |
| `assess` | submission, claims, item | MCP tool |
| `variant` | item, history | MCP tool |
| `grade` | evidence, item, claims | dojo default or MCP tool |

An implementation ladder, not a menu of equals: start with a manifest and MCP tools; add a
declarative prompt; escalate to A2A only when the capability needs its own loop, tools,
model or deployment. Built-in agents are tool-free by design; their value is context
control.

### Never-solve

Three structural guarantees:

1. dojo reads only manifest-declared student-visible files;
2. in-solve context types contain no evidence or assessment fields;
3. assessment tools are outside every in-solve agent's tool scope, and outputs are
   audited.

An A2A agent is trusted code. dojo guarantees what it sends, not what the agent knows; the
leak auditor covers the output, and a post-solve agent may see solutions because the
boundary has already lifted.

## Functional architecture

```text
pure domain     types, FSRS, evidence, grading, progress, plans
      ▲
app use cases   enroll, study, assess, talk, learn, discuss; ports only
      ▲
adapters        sqlite, llm providers, mcp, a2a, workspace, editor, terminal
      ▲
runtime         config, composition root, CLI, process lifecycle
```

- Domain modules import no IO modules; a purity test enforces it.
- The app layer depends on `Protocol` ports, not concrete adapters.
- `runtime/compose.py` is the only place that constructs adapters.
- Multi-effect actions use a plan/execute split.
- Expected outcomes are values; exceptions are for the exceptional.
- Heavy optional dependencies are imported lazily at module level.

## Runtime and configuration

One `settings.toml`, one provider and one `DOJO_API_KEY` serve the engine and every
curriculum. The key is in the environment, never the file. `[curricula.<id>]` tables are
preserved for a curriculum's own agent. A declared A2A `command` is probed and started by
dojo, then stopped on exit; a manual server is left alone.

The terminal is deliberately quiet: rounded panels, one dot-separated command line, a
compact progress tree, Markdown agent answers and numbered attempt history.

## Data

One database under `DOJO_DATA_DIR` (default `~/.local/share/dojo/dojo.db`), installed
curricula under `DOJO_CURRICULA_DIR`, workbench under `DOJO_WORKBENCH_DIR`. Un-enrolling is
a flag; catalog rows are never deleted. Missing items are marked not present, so history
stays addressable.

## Non-goals

- No curriculum authoring, curation or generation in the engine. The kit ships the spec,
  the example and the reference agent.
- No engine-owned judge, measurement framework, linter, IDE config or workbench renderer.
- No multi-user accounts, cloud sync or auto-update.
- No agent mesh. dojo mediates every hand-off.

For the normative manifest and wire contracts, see the
[Curriculum reference](curriculum-reference.md). For how this architecture was built, see
[Development history](development-history.md).

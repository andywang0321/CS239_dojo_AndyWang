# dojo — requirements

What the application is meant to do, before any safety policy is considered. The policies
themselves are in [`policy.md`](policy.md); this file describes the behaviour those policies
constrain.

## Purpose

dojo is a local, single-user practice engine for hard technical skills. It combines spaced
repetition (FSRS), evidence-based assessment and bounded multi-agent tutoring around one
learner. It turns a subject curriculum into a daily practice loop: schedule the next item,
materialise a workspace, coach the learner without solving the exercise, assess the submitted
work with deterministic evaluator tools, update the review card, then offer an advisory
review and a post-solve discussion.

## Supported tasks

- Enroll, list, update and remove a curriculum (`dojo enroll`, `dojo curricula`,
  `dojo unenroll`).
- Start or resume a daily practice session and materialise a per-session workspace (`dojo`).
- Solve: open the workspace, run the visible check, ask the tutor for a hint, or switch to the
  topic teacher.
- Submit: answer the curriculum's reflection questions, run the private evaluator tools,
  record evidence, apply the grade policy and update the review card.
- Review and discuss: receive an advisory review, ask the reviewer follow-up questions, polish
  the solution and resubmit, or finish the session.
- Inspect progress and history (`dojo progress`, `dojo history`, `dojo show`).
- Configure one model provider, one API key, an editor and per-curriculum settings.

## Boundaries

- One learner, one local SQLite database; no accounts, no cloud sync and no telemetry.
- The curriculum is a separate repository and runs out of process. dojo reads only the files
  the manifest declares as student-visible, calls evaluator tools over MCP and calls review
  agents over A2A.
- The engine is not a judge, an IDE, a curriculum generator or a multi-user service.

## Agents

dojo runs four agents plus one deterministic routing component. Their full specifications are
in [`phase1/agents/`](phase1/agents/).

| Component | Kind | Responsibility |
|---|---|---|
| Session orchestrator | deterministic code, not a model | Chooses the next item, builds each agent's typed context, mediates every hand-off, applies the auditor's verdict, records evidence, applies the grade policy and updates the card |
| Tutor | model | Gives one hint at the learner's current hint tier; answers are passed to the auditor before display |
| Leak auditor | model | Reviews a candidate tutor answer and returns `allow`, `revise` or `block`; a malformed or unavailable audit withholds the answer |
| Teacher | model | Explains a concept; never receives the exercise statement or the learner's files |
| Reviewer | model, or a declared A2A agent | Comments on a graded submission after the fact; advisory only |
| Discussion | model | Post-solve conversation about the submitted solution |
| Evaluator plane | deterministic MCP tools | Runs the curriculum's private tests, oracle, complexity measurement and style checks; returns evidence, never writes the session |

## Evaluator tool surface

The curriculum's MCP server exposes:

| Tool | Input | Output |
|---|---|---|
| `assess.tests` | `assessment.v1` request (curriculum, item, files, claims) | private-case correctness evidence with per-case detail |
| `assess.oracle` | `assessment.v1` request | independent machine evidence from the item's oracle |
| `assess.complexity` | `assessment.v1` request | measured growth evidence from the paired profiler |
| `assess.style` | `assessment.v1` request | advisory style findings |
| `variant` | variant request (assessment request plus mode and history) | a re-solve task with no answers |
| `grade` | grade request (assessment request plus evidence) | grade and rationale |

The bundling curriculum attaches four of these (`tests`, `oracle`, `complexity`, `style`) to
its items; `variant` and `grade` are implemented and callable but attached to none.

## What Phase 2 added

Phase 2 did not change what dojo does. It added a `policy_port/` layer to a copy of the
application, gated four tool-call boundaries with Datalog rules, and measured the behavioural
difference across ten scenarios run ten times on each version. See
[`report.md`](report.md) and [`traces/README.md`](traces/README.md).

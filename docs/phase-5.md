# Phase 5 — the NeetCode 150 curriculum

Status: in progress 2026-10-27. This is the phase plan; the curriculum repository holds the
detailed content inventory in
[`../neetcode-150.dojo/docs/port-plan.md`](../neetcode-150.dojo/docs/port-plan.md).

## 1. Goal

`neetcode-150.dojo` becomes the first complete dojo curriculum:

- the 18 patterns / 157 items from the old private curriculum, ported against the new
  manifest and `assessment.v1` contracts;
- the private evaluator package moved out of the old engine: the local registry, judge,
  measurement, static analysis, process isolation and the MCP server;
- the tutor/teacher/leak-auditor prompts and the hint ladder owned by the curriculum;
- a real NeetCode A2A reviewer with a `review` skill;
- the engine enrolls it, a representative 15 items and then the full corpus pass, and the
  post-solve review is advisory over A2A.

The end of this phase is a human-runnable rebuild: the exact commands to enroll, practise,
hint, learn, submit, review and inspect progress are written for a manual test before the
phase-6 cutover.

## 2. Naming

A curriculum repository is `<curriculum-id>.dojo`. The id is the manifest's
`[dojo].id`; the repository name is a convention, not a manifest field. The new NeetCode
repository is `neetcode-150.dojo`; its Python package stays `neetcode_dojo`. The old
`dojo-curriculum-neetcode-150` remains the read-only source reference.

## 3. Source and mapping

| source | destination |
|---|---|
| old `dojo-curriculum-neetcode-150` | new `neetcode-150.dojo` |
| old `curriculum.toml` | regenerated new-contract `curriculum.toml` |
| old `items/<item>.md` | `content/<item>/statement.md` |
| old `items/<item>.py` | `content/<item>/workspace/solution.py` |
| old `checks/<item>.py` | `content/<item>/workspace/check.py` |
| old `assessment/<item>.py` | `neetcode_dojo/assessment/<item>.py` |
| old engine `judge/` | `neetcode_dojo/judge/` |
| old engine `measure/` | `neetcode_dojo/measure/` |
| old engine `static.py`/`complexity.py`/`proc.py` | `neetcode_dojo/static.py`, `complexity.py`, `proc.py` |
| old tutor/reviewer prompts | `prompts/tutor.md`, `teacher.md`, `leak.md`, `reviewer.md` |
| old hint ladder | `policies/hints.toml` |
| old workbench | `content/<item>/workspace/` |

The content is copied, not rewritten; the port is a re-packaging. The old engine's
`curriculum.registry` import is replaced by a curriculum-local registry with the same
decorator surface.

## 4. What the curriculum owns

The evaluator, the cases, the oracles, the references, the measurement policy, the
reviewer rubric and the prompts. dojo owns the session, scheduling, evidence store and
the capability boundaries. The curriculum never imports the old engine or its history.

The private tree (`neetcode_dojo/assessment`, the references, the reviewer rubric) must
never reach the student, the tutor, the teacher or the leak auditor. The A2A reviewer gets
the statement, submitted files, evidence, grade and claims only.

## 5. Work packages

All four work in the `neetcode-150.dojo` repository.

### P5-A — evaluator core (branch `p5/core`)

- Port the old judge/measure/static/proc libraries into `neetcode_dojo/`, with their
  tests and offline case fixtures.
- Implement the curriculum-local registry with the old decorators
  (`cases`/`inputs`/`measure`/`oracle`/`reference`/`checker`) and the assessment loader.
- Implement the stdio MCP server with the `assess.tests`, `assess.oracle`,
  `assess.complexity`, `assess.style`, `variant` and `grade` tools, each returning
  `assessment.v1` `AssessmentResult` objects.
- Keep the judge subprocess-isolated and offline; no old-engine imports.
- Tests: parity with the old judge on the same submissions, tool schemas, error paths.

### P5-B — content and manifest (branch `p5/content`)

- Copy the 157 item statements, starter files, visible checks and assessment modules;
  replace the old registry import with the local registry.
- Generate the new-contract `curriculum.toml`: 18 topics, 157 items, evaluator
  declarations mirrored to the MCP tools, four LLM capabilities (assist/instruct/audit)
  and the A2A review, aliases, display words, source/license.
- Port the old prompts and hint ladder into `prompts/` and `policies/`; keep the private
  cases and reference solutions out of them.
- First the representative 15 items across every evaluator shape, with parity against the
  old judge; then the remaining 142.
- Tests: manifest validation through the engine loader, content/check coverage, assessment
  module registration, private-tree leak checks.

### P5-C — NeetCode reviewer (branch `p5/reviewer`)

- Port the old reviewer rubric/prompt into a real A2A agent under `reviewer/`.
- Serve the `review` skill with the official A2A SDK; card, server, executor, tests.
- The request is `review.v1`; the response is the engine's `ReviewResult` JSON. The
  reviewer may use its own tools/model, but the review is advisory and never the grade.
- Tests: card/skill, valid request, malformed request, no hidden assessment in the context.

### P5-D — integration and run instructions (after A/B/C)

- Enroll `neetcode-150.dojo` with the real engine; run the representative 15 end to end;
  then the full corpus smoke.
- Verify the representative evaluator shapes, the measured items, the in-place items, the
  predicate/checker items, the A2A review, and the engine's offline behavior.
- Fix engine gaps only if the real curriculum exposes one.
- Write the detailed manual runbook for the user: prerequisites, the A2A reviewer, settings,
  enroll, a session, hints/learn, submit, review, progress/history, the failure paths and
  the full-suite commands.

## 6. Acceptance

- `neetcode-150.dojo` passes its own `pytest`, `ruff`, `ruff format` and `ty`.
- The engine enrolls it (MCP tools and A2A card/skill probes pass) and can run the
  representative items and then the full corpus without a network except the local A2A
  reviewer.
- The evaluator parity report shows identical verdicts on the representative submissions.
- The reviewer returns a valid `ReviewResult`; the engine stores it and its A2A provenance;
  the grade/card are untouched.
- The manual runbook lets the user test every feature end to end before the cutover.
- The private tree is not readable by the tutor/teacher/leak auditor and no statement or
  assessment is published.

## 7. Phase 6

The cutover: back up the old `dojo` and old curriculum, rename the rebuild, force-push the
new engine over the old `dojo`, rename the new curriculum repository to its final name,
start the fresh single-user database, and discard the old history. That is a separate,
explicitly destructive step; the phase-5 runbook is the gate.

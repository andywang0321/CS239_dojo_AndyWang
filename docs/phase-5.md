# Phase 5 — the NeetCode 150 curriculum

Status: complete 2026-10-27. This is the phase plan and record; the curriculum repository
holds the detailed content inventory in
[`port-plan.md`](../../neetcode-150.dojo/docs/port-plan.md). The P6 pre-cutover setup and
credentials work that followed is recorded in section 9.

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
explicitly destructive step; the manual runbook is the gate.

## 8. Landing

Phase 5 landed 2026-10-27. The curriculum repo is `neetcode-150.dojo` (18 patterns, 157
items, 152 active + 5 retired), with the private evaluator server, prompts/hints, the
P5-C A2A reviewer at `127.0.0.1:8766` and [`runbook.md`](../../neetcode-150.dojo/docs/runbook.md).

- Curriculum: **346 tests** (223 curriculum + 123 reviewer), clean `ruff`/`format`/`ty`.
- Engine: **493 tests**, clean `ruff`/`ty`; one pre-existing docs-only format lint remains.
- Reference A2A agent: **17 tests**.
- Real integration: enrollment probed the six MCP tools and the A2A `review` skill;
  `contains_duplicate` passed tutor → `learn`/teacher → `practice` → `check` → `submit`
  (tests 26/26, oracle 26/26, complexity 1.17x, style pass, grade 3, card +2 days) and
  the P5-C review stored as `reviews.agent=reviewer/review` with an `a2a` `ai_calls` row;
  a predicate item (`encode_and_decode_strings`) passed its private checker; reviewer-down
  at enroll failed closed, reviewer-down at review kept the attempt and printed
  `review unavailable`; no-LLM-key and blocked-auditor paths withheld safely.
- The full corpus resolves (157 items/paths) and the offline suite loads all 157 private
  assessment modules; a full 157 submission run was not repeated.

Deviations recorded in the curriculum README/port plan: predicate visible checks print
`0 of 5` by design (private cases pass 26/26); `valid_palindrome`'s advisory complexity
`partial` leaves grade 3; style timeout is 60 (the core's `EvaluatorConfig.style_timeout`);
the sample was two end-to-end items plus failure paths, not all 157 submissions.

## 9. Pre-cutover setup and credentials (P6, complete)

Phase 5 closed 2026-10-27. Before the cutover, the P6 packages closed the setup and
credentials gap:

- **P6-A (engine)** — one provider and one `DOJO_API_KEY`, per-provider default models,
  `DOJO_EDITOR` over `[editor].command` (never `$EDITOR`/`$VISUAL`), and
  `[curricula.<id>]` tables preserved through the settings round-trip.
- **P6-B (engine)** — the TTY-only first-run setup: provider, optional base URL, the
  provider's default model, optional editor, hidden key, one-call validation, atomic
  `settings.toml`, then a marked shell-rc block backed up once and the `setup complete;
  close this terminal and open a new one` exit. `--no-setup` and `DOJO_NO_SETUP` skip the
  wizard; a skipped or non-TTY run with a missing config or key fails with an actionable
  message. The key-only step handles an existing config without rewriting it; mock needs
  no key.
- **P6-C (curriculum)** — the NeetCode reviewer reads the same `settings.toml` read-only
  and the same `DOJO_API_KEY`: `[llm]` for provider/model/base URL and
  `[curricula."neetcode-150".reviewer].model` for the review model. No key, no file, mock
  or an unparseable file keeps the deterministic review.
- **P6-D (engine docs)** — this section, the README and the design describe the one
  config/key; the curriculum runbook remains the manual gate.

Facts at the pre-cutover tip:

- Engine: **593 tests** (the phase-5 landing recorded 493); `pytest`, `ruff check`,
  `ruff format --check` and `ty` are clean.
- Curriculum: 223 evaluator/content tests plus **150 reviewer tests** after P6-C (the
  phase-5 landing recorded 123 reviewer tests).
- The manual runbook is
  [`runbook.md`](../../neetcode-150.dojo/docs/runbook.md).

Phase 6 is the explicitly destructive cutover: back up the old engine/curriculum, rename
the rebuild, force-push, rename the curriculum repo to its final name, start a fresh
single-user database and discard the old history. The runbook is the gate; neither phase 5
nor the P6 pre-cutover work ran the cutover.

After the first manual pass, a P7 polish package made the reviewer start with `dojo` via
the curriculum's `[agents.*].command`, stopped auto-opening the editor, moved the statement
into `solution.py` and hid the visible check, rendered reviews as Markdown, compacted
`progress`, and made the tutor's current solution explicit. A P8 pass added curriculum
`[[reflection]]` questions after submit (answers stored as claims and sent to the reviewer),
a deterministic claim-vs-measured complexity check, and the final compact roadmap tree.
The engine suite is now 593; the curriculum is 375. A P9 pass then added saved attempt
history (`dojo history`/`dojo show`), post-solve reviewer discussion and polish mode, with
per-stage solution snapshots and multiple attempts per session.

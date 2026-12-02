# Phase 1 — requirements, policies and recorded traces

What was submitted before Phase 2. Phase 2 did not change the application; it added the
enforcement layer and the experiments. This directory preserves the Phase 1 artefacts so the
submission is self-contained.

## What is here

| Path | What it is |
|---|---|
| `app.md` | The application description: purpose, supported tasks, boundaries |
| `policy.md` | The Phase 1 policies, as originally written |
| `tools.md` | The MCP tool surface the curriculum's evaluator server exposes |
| `agents/` | One specification per agent: orchestrator, tutor, auditor, teacher, reviewer, discussion, evaluator |
| `episodes/` | Three recorded sessions from the running app, each with its expected outcome and the policies it exercises |

`requirements.md` at the repository root is the consolidated version of `app.md`,
`tools.md` and `agents/`.

## Where the Phase 1 source is

- **dojo (the engine, and the app that was ported here):** this repository at commit
  `55056d7` — `git checkout 55056d7`. Phase 2 adds `policy.md` in `d8b20ce` and the port and
  experiments in `1c7d7fc` and later.
- **neetcode-150.dojo (the curriculum):** included at
  [`../neetcode-150.dojo/`](../neetcode-150.dojo/) so the project is runnable end to end. It is
  a separate project with its own manifest, MCP evaluator server and A2A reviewer; dojo never
  imports it.

## Note on `policy.md`

Phase 1 submitted the policy set that appears here as `policy.md`. Before translation it was
revised — split into reviewable sentences with stable `P1`–`P7` identifiers — because the
PolicyWeave translator and its review panel operate per sentence, and the course explicitly
allows revising the policy text before translation.

**The authoritative policy for Phase 2 is [`../policy.md`](../policy.md).** The copy here is
kept to show what was assessed in Phase 1.

## The Phase 1 traces

`episodes/example1.md` … `example3.md` are recorded `dojo show` sessions: the submitted
solution, the evaluator evidence, the learner's claims, the advisory review, the
conversation and the snapshot timeline, each with an expected outcome and a list of the
policies it exercises. They were produced by the running application, not by a test harness.

The Phase 2 traces — 200 runs across both app versions — are in
[`../traces/`](../traces/) and [`../runs/`](../runs/).

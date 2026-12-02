# dojo — application description

dojo is a local-first practice engine for hard technical skills. It combines spaced
repetition (FSRS), evidence-based assessment, and bounded multi-agent tutoring around a
single learner.

## Purpose

The application turns a subject curriculum into a daily practice loop: it schedules the
next item, materialises a workspace, coaches the learner without solving the exercise,
assesses a submission with deterministic evaluator tools, updates the FSRS card, and then
offers an advisory review and a post-solve discussion.

## Supported tasks

- Install, validate, enroll and update a curriculum (`dojo enroll`, `dojo curricula`,
  `dojo unenroll`).
- Start or resume a daily practice session and materialise a per-session workspace
  (`dojo`).
- Solve: open the workspace, run the visible check, ask the tutor for a hint, or switch to
  the topic teacher.
- Submit: answer curriculum reflection questions, run private evaluator tools, record
  evidence, apply the grade policy and update the FSRS card.
- Review and discuss: receive an advisory review, ask the reviewer follow-up questions,
  polish the solution and resubmit, or finish the session.
- Inspect progress and history (`dojo progress`, `dojo history`, `dojo show`).
- Configure one provider, one `DOJO_API_KEY`, an editor and per-curriculum settings.

## Boundaries

- One learner, one local SQLite database; no accounts, cloud sync or telemetry.
- The curriculum is a separate process/repository; dojo reads only manifest-declared
  student-visible files and calls evaluators over MCP and agents over A2A.
- The engine is not a judge, an IDE, a curriculum generator or a multi-user service.

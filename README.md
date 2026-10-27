# dojo

A local practice engine for spaced repetition and personalized multi-agent tutoring.

dojo supplies the learner: FSRS scheduling, sessions, evidence, agents and the terminal
interface. A **curriculum** supplies the subject — content, evaluation, measurement,
prompts and policy — as a separate repository.

> **Status: phase 2 complete (the practice loop).** Enrollment, the catalog, the daily
> session, assessment over MCP, evidence, grading and FSRS all work, and the example
> curriculum ships a real evaluator server. Phase 3 is the LLM tutor/teacher/reviewer;
> A2A follows. The old engine in `../dojo` is the reference; this checkout is the rebuild.

## Commands

```
dojo                            start or resume the daily practice session
dojo progress [curriculum]      roadmap and progress
dojo history [--limit N]        past sessions
dojo curricula                  enrolled curricula
dojo enroll <source>            install, validate, probe the server and enroll
dojo unenroll <curriculum>      pause an enrollment; history stays
dojo settings                   open the config file in your editor
```

Inside a session:

```
open       open the workspace in your editor
check      run the item's visible check command
submit     assess the workspace, record the attempt and end the session
quit       abandon the session; nothing is recorded
statement  print the statement again
help       the command list
```

`submit` snapshots the workspace, calls the curriculum's MCP evaluator tools, records the
evidence, computes the default grade, updates the FSRS card, and writes the attempt. A
failing or unresolved submission is recorded without creating a card; the item stays in
the queue. A due card is served as a re-solve warm-up and reviews the card.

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
[`docs/phase-2.md`](docs/phase-2.md) and the previous one in
[`docs/phase-1.md`](docs/phase-1.md). Start from
[`curriculum-kit/example/`](curriculum-kit/example/) if you are writing a curriculum; it
ships a real MCP evaluator server and private cases.

## What lives where

```
src/dojo/domain/     pure domain: vocabulary, FSRS, evidence, progress, task choice
src/dojo/app/        use cases: enroll, study, submit; ports
src/dojo/protocol/   the manifest, the assessment.v1 contract
src/dojo/adapters/   sqlite, installer, MCP, workspace, editor, settings
src/dojo/runtime/    config, composition root, CLI and the session loop
src/dojo/ui/         terminal views
curriculum-kit/      the example curriculum, its server and the authoring interface
```

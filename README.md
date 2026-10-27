# dojo

A local practice engine for spaced repetition and personalized multi-agent tutoring.

dojo supplies the learner: FSRS scheduling, sessions, evidence, agents and the terminal
interface. A **curriculum** supplies the subject — content, evaluation, measurement,
prompts and policy — as a separate repository.

> **Status: phase 1 complete (the bookkeeper).** Enrollment, the catalog, progress and the
> seven commands work. Phase 2 is the scripted practice loop; assessment, MCP and A2A
> follow. The old engine in `../dojo` is the reference; this checkout is the rebuild.

## Commands

```
dojo                            the daily entrypoint
dojo progress [curriculum]      roadmap and progress
dojo history [--limit N]        past sessions
dojo curricula                  enrolled curricula
dojo enroll <source>            install, validate and enroll a curriculum
dojo unenroll <curriculum>      pause an enrollment; history stays
dojo settings                   open the config file in your editor
```

## Development

Requires `uv >= 0.13` and Python 3.15.

```bash
uv sync
uv run pytest
uv run ruff check src tests
uv run ty check src tests
uv run dojo --help
```

The design is in [`docs/design.md`](docs/design.md), the curriculum format in
[`docs/curriculum-contract.md`](docs/curriculum-contract.md), and the current work plan in
[`docs/phase-1.md`](docs/phase-1.md). Start from
[`curriculum-kit/example/`](curriculum-kit/example/) if you are writing a curriculum.

## What lives where

```
src/dojo/domain/     pure domain: vocabulary, FSRS, evidence, progress
src/dojo/app/        use cases and ports
src/dojo/protocol/   the curriculum manifest contract
src/dojo/adapters/   sqlite, git, editor, installers
src/dojo/runtime/    config, composition root, CLI
curriculum-kit/      the example curriculum and authoring interface
```

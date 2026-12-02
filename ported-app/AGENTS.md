# AGENTS.md — working on dojo

dojo is the local-first practice engine: enrollment, FSRS scheduling, sessions, evidence,
the agent runtime and the terminal. A curriculum is a separate repository named
`<id>.dojo`; dojo never imports it.

The rebuild and cutover are complete. The docs describe the current engine, not a phase
plan: [`README.md`](README.md) is the product overview, [`docs/`](docs/) is the guide,
[`docs/architecture.md`](docs/architecture.md) is the boundary and
[`docs/contributing.md`](docs/contributing.md) is the development contract. There is no
pre-cutover variant to preserve.

## Toolchain

- Python 3.15 via `uv`; `uv sync`, `uv run`.
- `uv run pytest` (593 offline tests), `uv run ruff check src tests`,
  `uv run ruff format --check src tests`, `uv run ty check src tests`.
- `uv run dojo` runs the CLI from the checkout.
- In this sandbox, export
  `UV_CACHE_DIR=/Users/andywang/Projects/dojo-workspace/.uv-cache`.
- Dependencies are Pydantic, rich, httpx, mcp and a2a-sdk. Do not add one without the
  maintainer's agreement.
- Heavy optional imports use module-level `lazy`; not for domain types, `isinstance`
  names, or inside functions/`try` blocks.

## Rules

- **Functional core, imperative shell.** `domain/` is pure: no `os`, `subprocess`,
  `sqlite3`, `httpx`, sockets, `urllib`, `datetime.now()`. Time is passed in.
- **Ports at the app boundary.** `app/` depends on `Protocol` ports in `app/ports.py` and
  `app/repo.py`; only `runtime/compose.py` constructs adapters.
- **Small files.** Core files under `domain/`, `app/` and `protocol/` stay below 150
  lines; no source file over 300 without a written justification.
- **Expected outcomes are values.** Use `Outcome`, `Grade | None` and result dataclasses;
  exceptions are for the exceptional.
- **No magic state.** No import-time env reads, globals or import side effects.
- **Never-solve.** In-solve context must not contain evidence or assessment material;
  tutor answers go through the leak auditor and fail closed.
- **Private assessment stays private.** The engine reads only manifest-declared
  student-visible files. Do not put hidden tests, oracles, references or student history
  in a prompt, workspace or review request.

## Workflow

Work on a branch; keep `main` runnable. Run all four checks before reporting. Update the
docs when behavior changes, and keep links valid. Use conventional commits. The maintainer
reviews and merges.

The source layout is `domain/` (pure), `app/` (use cases/ports/agents), `protocol/`
(manifest and wire contracts), `adapters/` (SQLite, MCP, A2A, gateway, workspace, editor),
`runtime/` (composition, CLI, session) and `ui/` (terminal views). The example curriculum
and reference A2A reviewer are under `curriculum-kit/`.

For deeper context, read [`docs/architecture.md`](docs/architecture.md), the
[`docs/curriculum-reference.md`](docs/curriculum-reference.md) and
[`docs/development-history.md`](docs/development-history.md).

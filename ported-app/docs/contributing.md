# Contributing

dojo is a Python 3.15 project managed with [uv](https://docs.astral.sh/uv/). The engine
has no runtime dependency on a curriculum repository; the bundled example and the private
NeetCode curriculum exercise it.

## Set up

```bash
git clone https://github.com/andywang0321/dojo.git
cd dojo
uv sync
uv run dojo --version
```

`uv` installs the pinned Python and the development tools. For a globally available
command from this checkout, use `uv tool install --editable .`.

## Checks

```bash
uv run pytest                         # 593 offline tests
uv run ruff check src tests
uv run ruff format --check src tests
uv run ty check src tests
```

The tests are offline and deterministic. They use temporary databases, local bare git
repositories and the mock provider; no network, real home directory or real API key is
needed. The one A2A integration test binds loopback port 8765.

For the full test matrix including the private curriculum and reference agent, see
[Development history](development-history.md) and the curriculum's contributing guide.

## Source layout

```text
src/dojo/domain/       pure vocabulary, FSRS, evidence, progress, hints, tasks
src/dojo/app/          use cases, ports and the agent runtime (app/ai/)
src/dojo/protocol/     manifest, assessment.v1, review.v1, review/audit contracts
src/dojo/adapters/     sqlite, installer, MCP, A2A, gateway, workspace, editor
src/dojo/runtime/      config, composition root, CLI and the session loop
src/dojo/ui/           terminal views
curriculum-kit/        the example, reference A2A reviewer and authoring kit
tests/                 unit and integration tests
```

The architecture and invariants are in [Architecture](architecture.md).

## Code rules

- **Functional core, imperative shell.** `domain/` is pure: no `os`, `subprocess`,
  `sqlite3`, `httpx`, sockets, `urllib` or `datetime.now()`. Time is a parameter.
- **Ports at the app boundary.** `app/` depends on `Protocol` ports, never concrete
  adapters. `runtime/compose.py` constructs adapters.
- **Small files.** Core files under `domain/`, `app/` and `protocol/` stay below 150
  lines; no source file grows past 300 without a written justification.
- **Expected outcomes are values.** `Outcome`, `Grade | None`, result dataclasses.
  Exceptions are for the exceptional.
- **No magic state.** No env reads at import time, no globals, no import side effects.
- **No new dependency without discussion.** The approved set is Pydantic, rich, httpx,
  mcp and a2a-sdk.

## Tests

Every new behaviour gets a test that fails before the change. Prefer an integration test
through `main()` when the behaviour is user-visible, and a unit test for domain logic.
Keep new tests offline; redirect `DOJO_DATA_DIR`, `DOJO_CONFIG_DIR`, `DOJO_CURRICULA_DIR`
and `DOJO_DB_PATH` to `tmp_path`.

## Documentation

The docs are part of the product:

- [Install](install.md) and [Using dojo](using-dojo.md) for learners.
- [Curricula](curricula.md) and [Build a curriculum](curriculum-authoring.md) for
  curriculum authors.
- [Curriculum reference](curriculum-reference.md) for the normative manifest and wire
  contracts.
- [Architecture](architecture.md) for contributors.
- [Development history](development-history.md) for the milestones behind this shape.

Update links and examples when behavior changes. Do not describe the old engine or a
pre-cutover state as current.

## Branches and review

Work on a branch, keep `main` runnable, and report the checks you ran. Use conventional
commit messages (`feat:`, `fix:`, `docs:`). The project is single-maintainer today;
external contributions should open an issue or a draft pull request first.

## Releasing

See [Releasing](releasing.md). Do not publish under the PyPI name `dojo`; it belongs to an
unrelated project.

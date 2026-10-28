# AGENTS.md — working on dojo

Read this before touching the repository. It is the working agreement for humans and
subagents on the rebuild.

## 1. What this repository is

dojo is the engine: it enrolls curricula, schedules practice, runs the agents, records
evidence and hosts the terminal interface. A curriculum is a separate repository; this
checkout ships only the specification, the example and the authoring kit.

Phases 1-5 ([`docs/phase-1.md`](docs/phase-1.md), [`docs/phase-2.md`](docs/phase-2.md),
[`docs/phase-3.md`](docs/phase-3.md), [`docs/phase-4.md`](docs/phase-4.md),
[`docs/phase-5.md`](docs/phase-5.md)) are complete. The P6 pre-cutover setup and
credentials work is also complete: one provider, one `DOJO_API_KEY`, one `settings.toml`
with `[curricula.<id>]`, `DOJO_EDITOR`, the TTY-only first-run setup, and the NeetCode
reviewer using the same config and key. The P7 polish pass made `dojo` start declared A2A
agents, open the editor only on `open`, hide the visible check, prepend the statement to
`solution.py`, render Markdown reviews and compact `progress`; P8 added curriculum
`[[reflection]]` questions whose answers become reviewer claims, plus the final roadmap
tree; P9 added the saveable attempt history (`dojo history`/`dojo show`), post-solve
reviewer discussion and polish mode, with per-stage solution snapshots. The engine suite
is 593.
Phase 6, the cutover, is next. Read
[`docs/design.md`](docs/design.md) for the boundary and
[`docs/curriculum-contract.md`](docs/curriculum-contract.md) for the manifest.

## 2. Toolchain

- Python 3.15 (`requires-python = ">=3.15"`), managed by `uv`.
- `uv sync` for dependencies; `uv run` for everything.
- `uv run pytest`, `uv run ruff check src tests`, `uv run ruff format --check src tests`,
  `uv run ty check src tests`.
- `uv run dojo` runs the CLI.
- The `lazy` keyword is available and should be used at module level for heavy optional
  adapters (MCP/A2A SDKs, LLM providers, rich, prompt_toolkit). Do not use it for domain
  types, names used in `isinstance`, or inside functions/`try` blocks.
- Approved dependencies: phase 1's `pydantic`, `rich`, `packaging`; phase 2 adds `mcp`
  (client and the example server); phase 3 adds `httpx` (the model gateway); phase 4 adds
  `a2a-sdk` (the official A2A client and the reference agent). No other dependency
  without the orchestrator.

If you are in the sandboxed workspace, `uv`'s default cache is outside the writable
workspace. Export `UV_CACHE_DIR=/Users/andywang/Projects/dojo-workspace/.uv-cache` for
your commands. Do not commit the cache.

## 3. Branch protocol

`main` is the integration branch. Never commit to it directly.

1. Work in your own git worktree and branch, created by the orchestrator from `main`. The
   pre-cutover packages (credentials, setup, docs) use `p6/<name>` branches; the phase-6
   cutover, when it starts, uses the same `p6/<name>` prefix.
2. Stay in your worktree. Do not switch branches, rebase, merge, push, or touch another
   worktree.
3. Commit your work on your branch with a conventional message
   (`feat(manifest): ...`, `test(sqlite): ...`).
4. Report the branch, a short summary, the checks you ran, and anything you could not do.
5. The orchestrator reviews and merges. Do not merge yourself.

Every branch must keep `main` runnable at its merge point: no half-wired commands, no
tests that only pass with uncommitted files.

## 4. Code rules

- **Functional core, imperative shell.** `domain/` is pure: no `os`, `subprocess`,
  `sqlite3`, `httpx`, `socket`, `urllib`, no `datetime.now()`. Time is a parameter.
  `app/` depends on `Protocol` ports, never concrete adapters. `runtime/compose.py` is the
  only place that constructs adapters.
- **One level of abstraction per function.** A use case reads like a sentence; its
  helpers live one layer down. Do not write a helper used once for a minor operation.
- **Small files.** Core files (`domain/`, `app/`, `protocol/`) < 150 lines. No source file
  > 300 lines without a written justification in the PR/branch report. Tests may be
  longer.
- **Typed and self-documenting.** Annotate everything. Use `type` aliases for domain
  vocabulary. Prefer frozen dataclasses, `Protocol`, and composition; no class
  hierarchies. Names carry the meaning; docstrings only for contracts that are not
  obvious.
- **Expected outcomes are values.** `Outcome`, `Grade | None`, `Result` types. Exceptions
  are for the exceptional.
- **No magic state.** No module-level env reads, no globals, no import side effects.
- **No new dependency without the orchestrator's approval.** Phase 1 uses `pydantic`,
  `rich`, `packaging`; phase 2 adds `mcp`; phase 3 adds `httpx`; phase 4 adds `a2a-sdk`. Everything else is
  the standard library.

## 5. File ownership (phase 1, completed)

| package | owned files |
|---|---|
| WP1 domain | `domain/schedule.py`, `domain/evidence.py`, `domain/progress.py`, their tests |
| WP2 manifest | `protocol/manifest.py`, `protocol/validate.py`, `protocol/catalog.py`, `protocol/paths.py`, manifest tests/fixtures |
| WP3 sqlite | `adapters/sqlite/`, store tests |
| WP4 runtime | `runtime/`, `app/enroll.py`, `app/settings.py`, `adapters/installer.py`, `adapters/editor.py`, `adapters/toml_settings.py`, `ui/`, CLI tests |

The scaffold files (`domain/ids.py`, `domain/catalog.py`, `domain/learning.py`,
`domain/settings.py`, `app/ports.py`) are shared. Do not edit them; if a change is
genuinely required, report it to the orchestrator instead of changing it unilaterally.

### Phase 2 (completed)

| package | owned files |
|---|---|
| P2-A store | `adapters/sqlite/`, store tests |
| P2-B MCP | `adapters/mcp.py`, MCP test fixtures/servers, `curriculum-kit/example/` (server, project, manifest), example assertions in `tests/unit/test_manifest.py` |
| P2-C study | `adapters/workspace.py`, `domain/task.py`, `app/study.py`, `app/submit.py`, their tests |
| P2-D session | `runtime/config.py`, `runtime/compose.py`, `runtime/commands/daily.py`, `runtime/commands/enroll.py`, `app/enroll.py`, `ui/`, CLI/session tests |

The phase-2 shared scaffold (`domain/learning.py`, `app/ports.py`,
`protocol/contracts.py`, `pyproject.toml`, `uv.lock`, the sqlite stubs) is
orchestrator-owned; report a needed change instead of editing it.

### Phase 5 (completed)

This phase lives in the separate `neetcode-150.dojo` repository; its `AGENTS.md` is the
working agreement there. The engine changes only if the real curriculum exposes a gap.

| package | scope |
|---|---|
| P5-A evaluator core | curriculum registry, judge, measurement, static analysis, process isolation, MCP server, tests |
| P5-B content + manifest | 157 items, content/checks, assessment modules, manifest, prompts, hints, tests |
| P5-C reviewer | the NeetCode A2A reviewer, rubric, card/server, tests |
| P5-D integration | engine enrollment, representative/full items, run instructions |

### Phase 4 (completed)

| package | owned files |
|---|---|
| P4-A engine A2A | `app/a2a.py`, `adapters/a2a.py`, `app/enroll.py`, `runtime/compose.py`, `runtime/commands/review.py`; the catalog-agents persistence in `adapters/sqlite/` (schema v4, authorized), the A2A/loader/store tests |
| P4-B reviewer | `curriculum-kit/a2a-reviewer/` |
| P4-C integration | `curriculum-kit/example/`, the phase-3 test updates, the A2A integration test/demo |

The phase-4 shared scaffold (the `[agents.*]` model and `Agent` value, `ReviewRequest`/
`ReviewEvidence`, `a2a-sdk`, `pyproject.toml`, `uv.lock`) is orchestrator-owned; report a
needed change instead of editing it.

### Phase 3 (completed)

| package | owned files |
|---|---|
| P3-A gateway | `adapters/llm/`, `adapters/toml_settings.py`, settings and gateway tests |
| P3-B store | `adapters/sqlite/`, store tests |
| P3-C agents | `domain/hints.py`, `app/ai/`, agent tests |
| P3-D session | `runtime/compose.py`, `runtime/commands/daily.py`, `ui/`, `curriculum-kit/example/` (prompts, hints, capabilities), the loader's hint-policy validation, session tests |

The phase-3 shared scaffold (`app/llm.py`, `protocol/contracts.py`, `domain/ai.py`,
`domain/learning.py`, `app/ports.py`, `pyproject.toml`, `uv.lock`, the sqlite stubs) is
orchestrator-owned; report a needed change instead of editing it.

## 6. Tests and checks

- Tests are offline and deterministic. No network, no real home directory, no real
  database. Redirect `DOJO_DATA_DIR`, `DOJO_CONFIG_DIR`, `DOJO_CURRICULA_DIR`,
  `DOJO_DB_PATH` to `tmp_path`.
- Use fixed datetimes for scheduling tests; never assert on wall-clock timing.
- Git tests use a local bare repository, never a remote.
- The example curriculum in `curriculum-kit/example/` is the loader's test double.
- Every new behaviour gets a test that fails before the change.

## 7. Content, secrets and private data

- This repository ships no curriculum content beyond `curriculum-kit/example/`.
- Never commit a database, a workbench file, an attempt log, a debug log, an API key or a
  `.env`.
- The old `dojo` checkout and the old NeetCode curriculum are reference material only.
  Do not import them, copy their content here, or depend on them.
- `license = "private"` in a curriculum means never publish. The NeetCode statements are
  LeetCode's; they stay in the private curriculum repository.

## 8. Definition of done

- `uv run pytest`, `uv run ruff check src tests`, `uv run ruff format --check src tests`
  and `uv run ty check src tests` pass.
- Domain purity, line budgets and the eight-command surface are enforced by tests.
- Docs describe the code that exists.
- The branch report names the checks and any deliberate deviation.

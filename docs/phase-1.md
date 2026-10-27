# Phase 1 — the bookkeeper

Status: complete 2026-10-27. This is the work plan for the first slice of the rebuild.

## 1. Goal

A runnable, tested dojo that can install and enroll a curriculum, remember it, and show
the learner where they are. No assessment, no LLM, no MCP, no A2A, no practice session
yet — those are phase 2 onward. The point of this phase is that the contract, the domain
core and the bookkeeping are right before anything depends on them.

Demo at the end of the phase:

```bash
uv run dojo enroll ./curriculum-kit/example
uv run dojo curricula          # example, 3 items, 2 topics
uv run dojo progress           # roadmap: next up · shout
uv run dojo history            # no sessions yet
uv run dojo settings           # opens ~/.config/dojo/settings.toml in $EDITOR
uv run dojo unenroll example
```

`uv run dojo` (no arguments) resolves the active curriculum and prints the daily plan:
due cards, next item, progress. The practice loop is phase 2.

## 2. Non-goals

- No workspace materialisation, `check`, `submit`, sessions or attempts.
- No MCP client, no A2A client, no LLM gateway.
- No assessment, evidence production or grading of real work. The domain types and the
  default grade rule exist and are tested; nothing calls them yet.
- No remote curricula, no auto-update, no migration from the old database. History is
  discarded by decision.
- No curriculum authoring tooling beyond the example and this contract.

## 3. Architecture

The layers and the module layout are in [`design.md`](design.md) §6. Phase 1 creates:

```
src/dojo/
  domain/        ids, catalog, learning, settings, schedule, evidence, progress
  app/           ports, enroll, settings
  protocol/      manifest, validate, paths
  adapters/      sqlite/, git, local_install, editor
  runtime/       config, compose, cli, commands/
  ui/            render
tests/
  unit/ integration/ fixtures/
curriculum-kit/example/
```

`domain/` is pure: no `os`, `subprocess`, `sqlite3`, `httpx`, `socket`, `urllib`.
`app/` may call ports but constructs no adapters. `runtime/compose.py` is the only place
that knows concrete adapters. A purity test asserts the domain import graph.

The editor is dojo's: `dojo settings` and, from phase 2, `dojo` open files with the
configured editor or `$VISUAL`/`$EDITOR`. No IDE-specific config generation.

## 4. Domain interfaces

The scaffold defines the vocabulary in `domain/ids.py`, `domain/catalog.py`,
`domain/learning.py` and `domain/settings.py`. Phase 1 adds the pure behaviour:

```python
# domain/schedule.py
def new_card(curriculum: CurriculumId, item: ItemId, grade: Grade, now: datetime) -> Card
def review(card: Card, grade: Grade, now: datetime) -> Card
def is_due(card: Card, now: datetime) -> bool
def due_cards(cards: Iterable[Card], now: datetime) -> list[Card]

# domain/evidence.py
def grade_from_evidence(evidence: Sequence[Evidence], required: Collection[EvaluatorId]) -> Grade | None
def strongest_assurance(evidence: Sequence[Evidence]) -> Assurance | None

# domain/progress.py
class ItemStatus(StrEnum): DONE, DUE, NEXT, OPEN, LOCKED, RETIRED
@dataclass ItemProgress(item: Item, status: ItemStatus)
@dataclass TopicProgress(topic: Topic, items: tuple[ItemProgress, ...], complete: bool, unlocked: bool)
@dataclass Progress(curriculum: CurriculumId, topics: tuple[TopicProgress, ...], done: int, total: int)
@dataclass DailyPlan(due: tuple[Card, ...], next_item: Item | None)
def next_item(curriculum: Curriculum, cards: Iterable[Card], now: datetime) -> Item | None
def build_progress(curriculum: Curriculum, cards: Iterable[Card], now: datetime) -> Progress
def daily_plan(curriculum: Curriculum, cards: Iterable[Card], now: datetime) -> DailyPlan
```

Rules:

- FSRS-4.5 with the published default weights. UTC-aware datetimes only; a naive datetime
  is a programming error. Grades are 1–4.
- A card is created from its first review: `new_card` seeds stability and difficulty from
  the grade, sets `reps = 1`, `lapses = (grade == 1)`, `last_review_at = created_at = now`,
  and schedules the first interval. `review` derives retrievability from the elapsed time
  since `last_review_at` (falling back to `created_at`), applies the published success or
  lapse update, and floors a lapse at stability 0.1.
- Intervals are whole days, at least one, capped at `MAX_INTERVAL_DAYS = 365` — a product
  decision, not an FSRS default.
- `next_item` walks topics in declaration order, skips retired items and items with a card,
  and returns the first item in the first unlocked topic. A topic is unlocked when every
  prerequisite topic is complete. A topic is complete when every non-retired item in it
  has a card (a topic holding only retired items is complete).
- `build_progress` returns one `TopicProgress` per topic and an `ItemProgress` per item,
  using the statuses above. `done` counts carded, non-retired items; `total` counts
  non-retired items; a retired item keeps the `RETIRED` status even when it has a card.
- `daily_plan` returns only due cards whose item is present and not retired, earliest
  first (ties on item id), plus the next item. A card for a removed item is not served.
- `grade_from_evidence` is the default policy: a missing required evaluator, or any
  required `error`/`unresolved`, leaves the grade `None` (conservatively, even alongside a
  failure); otherwise a required failure is 1, a required partial is 2, and all required
  passes is 3. With no required evaluators the best outcome decides (pass 3, partial 2,
  fail 1). It never returns 4; grade 4 is a curriculum decision (phase 2).
- No IO. No `datetime.now()` inside these functions; `now` is a parameter. A purity test
  parses the domain package's AST and refuses IO imports, clocks, `pathlib` IO methods and
  environment reads.

## 5. Manifest loader

`protocol/manifest.py` parses `curriculum.toml` with `tomllib` into Pydantic models
(`extra="forbid"`), then `protocol/validate.py` applies the semantic rules in
[`curriculum-contract.md`](curriculum-contract.md) §4 and `protocol/catalog.py` maps the
validated manifest into the domain `Curriculum`. `protocol/paths.py` owns the
inside-the-root check.

`load_manifest(root: Path) -> Curriculum` raises `ManifestErrors` carrying every problem
(path + message). A curriculum with a malformed manifest is never half-installed.

`Curriculum.root` and every item's `statement`/`workspace` are resolved absolute paths.
A git source is validated in its temporary clone and then moved; the app must load the
manifest **again from the installed root** before saving the catalog, or the stored paths
will point at the discarded temporary directory.

The loader does not start the server, call a tool, or import curriculum code. The engine
version is read from `dojo.__version__`.

## 6. Store

One SQLite database, single user, fresh schema. `adapters/sqlite/schema.py` owns the DDL
and `PRAGMA user_version`; `store.py` implements `app.ports.Repo`; `migrate.py` runs
`initialize(conn)` (idempotent) and is the place future additive migrations go.

Tables and invariants:

| table | key columns | invariant |
|---|---|---|
| `curricula` | `curriculum_id` PK, title, version, source, license, root, manifest_hash, installed_at, enrolled_at, display_json, server_json, capabilities_json, contracts_json, aliases_json | `enrolled_at IS NULL` means installed but not enrolled; `installed_at` is set once |
| `topics` | (`curriculum_id`, `topic_id`) PK, title, summary, prereqs_json, position, present | rows are never deleted; missing topics get `present = 0` |
| `items` | (`curriculum_id`, `item_id`) PK, topic_id, title, difficulty, external_id, position, retired, present, statement, workspace, check_json, evaluators_json, claims_json | `UNIQUE(curriculum_id, external_id) WHERE external_id IS NOT NULL`; cards are `ON DELETE RESTRICT` |
| `evaluators` | (`curriculum_id`, `evaluator_id`) PK, tool, assurance, required, timeout_seconds, position, present | mirrored from the manifest; order is preserved |
| `cards` | (`curriculum_id`, `item_id`) PK, stability, difficulty, reps, lapses, due_at, last_review_at, created_at | one card per item; no users |
| `sessions` | `session_id` PK, curriculum_id, item_id NULL, kind, phase, started_at, ended_at, status | a session with no attempt records nothing |
| `attempts` | `attempt_id` PK, session_id, curriculum_id, item_id, kind, revision, submitted_at, duration_seconds, hint_count, grade, outcome, claims_json | grade `CHECK (grade BETWEEN 1 AND 4)` when not null |
| `attempt_files` | (`attempt_id`, `revision`, `path`) PK, content, sha256 | one snapshot per revision |
| `evidence` | `evidence_id` PK, attempt_id, evaluator_id, assurance, outcome, score, summary, details_json, produced_at | assurance/outcome use the domain vocabulary |
| `reviews` | `attempt_id` PK, agent, content, created_at | one review per attempt |

The raw manifest is not stored: the normalized catalog plus the `curricula` JSON columns
reconstruct the domain `Curriculum`, and `manifest_hash` is the audit handle.

`save_curriculum` upserts the catalog, sets `present = 0` for rows not in the new manifest,
never deletes catalog rows, and preserves cards/attempts. `set_enrolled` flips
`enrolled_at`. `curricula()` returns `CurriculumRecord`s with item/done counts.
`curriculum(id)` reconstructs the domain `Curriculum` from the catalog rows.
`history(limit)` returns submitted attempts as `SessionRecord`s (empty in phase 1).

Connections: `sqlite3`, `row_factory = sqlite3.Row`, `PRAGMA foreign_keys = ON`,
`journal_mode = WAL`. Transactions at the method boundary. No SQL outside the adapter.

## 7. Commands

Argparse, one module per command under `runtime/commands/`. The CLI parses, calls an app
use case, renders, and returns an exit code. It contains no SQL, no manifest parsing, no
domain rules.

| command | behaviour |
|---|---|
| `dojo` | load settings + repo; resolve the active curriculum (or the first enrolled); print a Today panel: curriculum title, due count, next item, done/total. If nothing is enrolled, print the one command that fixes it and exit 0. |
| `dojo progress [curriculum]` | resolve the curriculum (argument, else active, else the only enrolled); print topics in order with each item's status: `done`, `due`, `next`, `open`, `locked`, `retired`. Include a done/total summary. |
| `dojo history [--limit N]` | table of submitted sessions (date, curriculum, item, grade, outcome); "No sessions yet." when empty. |
| `dojo curricula` | table of enrolled curricula (active marker, id, title, version, items, path); "No curricula enrolled..." when empty. |
| `dojo enroll <source>` | prepare → load/validate the prepared manifest (for its id) → commit install → load the manifest again from the installed root (so paths are final) → save catalog → enroll → set active if none. Print id, title, item count, path. On validation failure: print every problem, discard the prepared install, exit 1. |
| `dojo unenroll <curriculum>` | mark not enrolled; keep the catalog and history; if it was active, clear the active setting (or choose the first remaining enrolled). Exit 1 if unknown. |
| `dojo settings` | create `~/.config/dojo/settings.toml` from the template if missing; open it — even when its TOML is malformed, so the user can repair it — with the configured editor, else `$VISUAL`/`$EDITOR`; if neither, print the path and exit 0. |

`dojo enroll` accepts a local path or a git URL (`https://`, `ssh://`, `git@`, or a
`github.com/owner/repo` shorthand). Local sources are symlinked; git sources are cloned
into a temporary directory, validated, moved into place, and then re-loaded from the final
root. Re-enrolling a git source replaces the installed clone; re-enrolling a local source
re-validates the target. A prepared install that fails validation is removed, never left
half-installed.

Paths:

| env | default |
|---|---|
| `DOJO_DATA_DIR` | `$XDG_DATA_HOME/dojo` or `~/.local/share/dojo` |
| `DOJO_CONFIG_DIR` | `$XDG_CONFIG_HOME/dojo` or `~/.config/dojo` |
| `DOJO_CURRICULA_DIR` | `$DOJO_DATA_DIR/curricula` |
| `DOJO_DB_PATH` | `$DOJO_DATA_DIR/dojo.db` |

No module-level reads of env or homedir; a `Paths.from_env()` factory is called by the
composition root so tests can redirect everything.

## 8. Work packages

Each package gets its own git worktree and branch off `main`. It owns the listed files;
it must not edit another package's files or `main`. It commits on its branch and reports
the branch name, a summary, the commands it ran, and anything it could not do.

### WP1 — domain core (branch `p1/domain`)

Owns `src/dojo/domain/schedule.py`, `evidence.py`, `progress.py` and their unit tests.
Depends only on the scaffold types. Acceptance: FSRS tests with fixed datetimes; monotone
intervals for grades 3/4, lapse on grade 1; `next_item` and `build_progress` tests with
synthetic cards; purity test passes; every file < 150 lines; `ruff` and `ty` clean.

### WP2 — manifest (branch `p1/manifest`)

Owns `src/dojo/protocol/manifest.py`, `validate.py`, `catalog.py`, `paths.py`, and
`tests/unit/test_manifest.py` plus fixtures. Depends on the domain catalog types and the
example curriculum. Acceptance: the example manifest loads; one invalid case per rule in
the contract produces a collected error, not a crash; engine range checked; path traversal
refused; duplicate ids/external ids refused; forward prereq refused; unknown key refused;
files < 150 lines; `ruff` and `ty` clean.

### WP3 — sqlite store (branch `p1/sqlite`)

Owns `src/dojo/adapters/sqlite/` and `tests/integration/test_store.py`. Depends on the
domain types and `app.ports.Repo`. Acceptance: fresh DB initializes; `save_curriculum`
upserts, marks missing rows `present = 0`, preserves cards; enroll/unenroll round-trip;
`curricula()` counts; `curriculum()` reconstructs the domain type; duplicate external id
raises; FK violation raises; `history` empty; file < 150 lines (split if needed); `ruff`
and `ty` clean.

### WP4 — runtime and commands (branch `p1/cli`)

Owns `src/dojo/runtime/`, `src/dojo/app/enroll.py`, `app/settings.py`,
`src/dojo/adapters/git.py`, `local_install.py`, `editor.py`, `src/dojo/ui/`, and the CLI
integration tests. Starts after WP2 and WP3 are merged. Acceptance: all seven commands
work against `curriculum-kit/example`; `dojo --help` lists exactly the seven commands;
enroll/unenroll/progress/curricula/history/settings tested with redirected env; a
validation failure leaves no install behind and exits 1; the editor is injected in tests;
`dojo settings` prints the path when no editor is configured; no command reads the real
home directory; `ruff` and `ty` clean.

WP1–WP3 run in parallel. WP4 starts after WP2 and WP3 merge. The orchestrator reviews and
merges each branch in dependency order, then runs the full suite and the demo.

## 9. Definition of done

- `uv run pytest`, `uv run ruff check src tests`, `uv run ruff format --check src tests`
  and `uv run ty check src tests` pass.
- The demo in §1 runs exactly as written, with no real user state touched.
- Domain purity, line budgets and the seven-command surface are enforced by tests.
- `README.md`, `AGENTS.md`, `docs/design.md`, `docs/curriculum-contract.md` and this file
  describe the code that exists, not a future state.
- No curriculum content, secrets, database or workbench file is committed.

## 10. Risks

- **Manifest/validation scope creep.** Phase 1 validates statically only. Resist adding a
  server handshake before phase 2.
- **Store schema churn.** Phase 2 will add assessment/agent columns; keep phase 1
  migrations additive and the port stable.
- **CLI becoming the app.** Commands parse and render; use cases own behaviour. A command
  over ~120 lines is a smell.
- **Purity erosion.** The first `datetime.now()` or `os.environ` in `domain/` is the
  moment the functional core starts to rot. The purity test is the guard.

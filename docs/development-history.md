# Development history

dojo was rebuilt from an earlier, larger application. The rebuild kept the ideas that had
proved useful and replaced the parts that had become entangled: a curriculum-specific
judge, an embedded workbench and a single-subject database.

## The rebuild

The new engine was built in vertical phases, each keeping the previous surface runnable.

| phase | what landed |
|---|---|
| 1 — bookkeeper | domain vocabulary, FSRS scheduling, evidence, manifest loader, SQLite store, enrollment and the command surface |
| 2 — practice loop | workspace materialisation, visible check, submission, MCP evaluator contract, grading and cards |
| 3 — agents | model gateway, tutor, teacher, reviewer and leak auditor, hint levels, provenance |
| 4 — A2A | agent declarations, `review.v1`, the A2A client and process lifecycle, the reference reviewer |
| 5 — NeetCode | the private 157-item curriculum, MCP judge/measurement, complexity measurement, hints and the NeetCode reviewer |
| P6 — pre-cutover | one provider, one `DOJO_API_KEY`, one `settings.toml`, `[curricula.<id>]`, `DOJO_EDITOR`, the first-run wizard |
| P7 — polish | dojo starts declared A2A agents; editor only on `open`; statement in `solution.py`; hidden check; rounded panels; Markdown reviews; compact progress |
| P8 — reflection | curriculum `[[reflection]]` questions whose answers become reviewer claims; final roadmap tree |
| P9 — history and discussion | post-solve discussion, polish mode, saved conversation and snapshots, numbered `history`/`show`, schema v6 |
| 6 — cutover | backup, rename, force-push the new engine, fresh database, archived old repos, published docs |

The cutover replaced the old engine and old curriculum. The old repositories remain in a
local backup and are not runtime dependencies. The current engine is version 0.1.0.

## Decisions that shaped it

- **The curriculum is a process, not a package.** dojo reads only manifest-declared
  student-visible files; evaluators speak MCP and agents speak A2A. This keeps the private
  assessment tree out of the engine and lets a curriculum use any language.
- **Evidence, not vibes.** A grade and a card come from evidence with an assurance kind.
  A review is advisory and cannot change either. `unresolved` is a normal outcome.
- **Never-solve is structural.** In-solve context has no evidence fields, assessment tools
  are outside the tutor's scope, and every tutor answer is leak-audited. A failed audit
  withholds the answer.
- **One provider, one key, one file.** The engine and every curriculum share the gateway,
  the key and `settings.toml`; a curriculum may read its own `[curricula.<id>]` table.
- **Local-first.** One learner, one SQLite database, no account system, no cloud sync.
  History is valuable but discardable; the schema migrates forward.
- **Small vertical slices.** Each phase left `main` runnable, with tests for the new
  surface rather than a big-bang merge.

## Current shape

- Engine: 593 offline tests; ruff, format and ty clean.
- NeetCode curriculum: 375 tests (224 evaluator/content + 151 reviewer); the 15 optional
  old-engine parity tests skip without the archived engine, and ruff/ty are clean.
- Reference A2A reviewer: 17 tests.
- Schema: version 6 (session mode, discussion transcript, solution snapshots).
- Eight commands: the daily entrypoint plus `progress`, `history`, `show`, `curricula`,
  `enroll`, `unenroll` and `settings`.

For the code-level shape, see [Architecture](architecture.md). The private NeetCode
curriculum has its own `docs/development-history.md` with the port and parity record.

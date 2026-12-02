# dojo

**A local-first practice engine for hard skills.** dojo schedules what you practise,
grades what you submit, and gives you a tutor, a reviewer and a post-solve conversation.
Your history stays in a local SQLite database; a curriculum must explicitly declare a
remote reviewer to send a submission off the machine.

```text
dojo> submit
...
Grade: 3 (pass)           Next review: in 2 days
...
dojo> why is the set needed here?
╭─────────────────────────── reviewer · discussion ────────────────────────────╮
│ The set makes membership O(1), which is what keeps the whole solution linear. │
╰──────────────────────────────────────────────────────────────────────────────╯
```

## Mission

Make deliberate practice the default way people learn hard technical skills.

## Vision

A local-first learning engine where the learner owns their data, AI coaches instead of
solving, and any subject can ship a rigorous, independently maintained curriculum.

## Why dojo

- **Evidence, not vibes.** An attempt is graded by the curriculum's evaluators. A review
  is advisory and never changes the grade or the schedule.
- **Spaced repetition for real work.** FSRS schedules the items you actually solved, and
  due cards return as warm-up re-solves.
- **A tutor that will not solve it.** The in-solve tutor sees your current code and gives
  one hint at a time; a leak auditor withholds answers that give too much away.
- **A reviewer after the solve.** Submit, then ask the reviewer about the code, the
  evidence and the complexity. `polish` returns to the editor for another attempt.
- **The subject is a separate repository.** A curriculum supplies content, evaluators,
  prompts and policy. dojo only knows the learner.

## Quick start

Requirements: [uv](https://docs.astral.sh/uv/) 0.13+ (it installs Python 3.15), a terminal,
and an API key or the offline `mock` provider.

```bash
git clone https://github.com/andywang0321/dojo.git
cd dojo
uv tool install .
uv tool update-shell
dojo --version
```

`uv tool install` gives you a global `dojo` command; you do not need `uv run dojo`.

The first `dojo` runs the setup wizard (provider, model, editor, one `DOJO_API_KEY`). It
writes `~/.config/dojo/settings.toml`, puts the key in a marked shell-rc block, and exits.
Open a new terminal, then enroll a curriculum:

```bash
# NeetCode 150 — private; requires access
cd ..
git clone git@github.com:andywang0321/neetcode-150.dojo.git
dojo enroll ./neetcode-150.dojo

dojo curricula
dojo progress
dojo
```

Or try the public bundled example in [`curriculum-kit/example/`](curriculum-kit/example/);
its [README](curriculum-kit/example/README.md) shows the one required reviewer process.

> **Not on PyPI yet.** The PyPI name `dojo` belongs to an unrelated project. Install from
> source until the distribution is published; see [Releasing](docs/releasing.md).

## Commands

```text
dojo                       start or resume today's session
dojo progress [curriculum] roadmap and progress
dojo history [N|all]       past attempts (default last 5)
dojo show <n>              one attempt: solution, evidence, review, conversation
dojo curricula             installed and enrolled curricula
dojo enroll <source>       install, validate and enroll a curriculum
dojo unenroll <id>         pause an enrollment; history stays
dojo settings              open the settings file
```

Inside a solve: `open`, `check`, `submit`, `learn`, `quit`, `statement`, `help`, or ask the
tutor anything. After a submit: `polish`, `done`, or ask the reviewer.

## Documentation

| guide | for |
|---|---|
| [Install and first run](docs/install.md) | installing, setup, enrolling a curriculum |
| [Using dojo](docs/using-dojo.md) | the daily loop, hints, reviews, discussion, history |
| [Configuration](docs/configuration.md) | providers, keys, editor, paths and backups |
| [Curricula](docs/curricula.md) | what a curriculum is and how to use one |
| [Build a curriculum](docs/curriculum-authoring.md) | authoring a subject for dojo |
| [Curriculum reference](docs/curriculum-reference.md) | the normative manifest and contracts |
| [Architecture](docs/architecture.md) | the boundary, domain, agents and data |
| [Contributing](docs/contributing.md) | development setup, tests and code rules |
| [Releasing](docs/releasing.md) | PyPI, Homebrew and the install story |
| [Development history](docs/development-history.md) | how the rebuild got here |

## Development

```bash
uv sync
uv run pytest                 # 593 offline tests
uv run ruff check src tests
uv run ruff format --check src tests
uv run ty check src tests
```

The engine is Python 3.15. The example curriculum and reference A2A reviewer live in
[`curriculum-kit/`](curriculum-kit/); the private NeetCode curriculum is a separate
repository.

## Status

The rebuild is complete and in use. Schema version 6; eight commands; one learner, one
local SQLite database. There is no cloud account, telemetry or sync.

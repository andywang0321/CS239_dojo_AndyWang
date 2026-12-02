# dojo Phase 2 — reproduction guide

## What this is

**dojo** is a local, single-user study app for coding-interview practice: it schedules exercises with spaced repetition and coaches the learner with four AI agents, including a tutor (hints) and a leak auditor (withholds answers). The problems come from a **curriculum**, a separate repository whose helper processes include an **MCP evaluator server** (grades code) and an **A2A review agent**.

This branch contains a **PolicyWeave** port of dojo and the test evidence. PolicyWeave translates safety policies into Datalog rules (a declarative logic language) and injects a **gate** at every tool-call boundary — where the app calls a model, starts a process or sends a message. A gate records the call as facts, asks the engine for `Allow`/`Deny`, and blocks unless `Allow` holds and no `Deny` holds.

## What is in this branch

The branch holds the deliverables.

| Path | What it is |
|---|---|
| `policy.md` | Policies P1–P7 the port should enforce |
| `ported-app/` | Port output: `policy_port/` (adapter, binding, `rules.dl`, 25 tests), `back-translation/` (plain-language reading of the rules), `review.json` |
| `test_cases.json` | Ten scenarios: task, fixtures, expectation |
| `run.py` | Original harness: drives dojo, checks each sample |
| `translated_harness.py` | Generated runner: `--side`, recording, results, summary |
| `runs/` | 200 `result.json`, 100 ported trajectories, gates, `run.json` |
| `traces/README.md` | How to read a trace, the three required traces, which policy each scenario exercises |
| `requirements.md` | What the app does: purpose, tasks, boundaries, agents, tool surface |
| `phase1/` | The Phase 1 requirements, policy and three recorded traces |
| `neetcode-150.dojo/` | The curriculum, included so the project runs end to end |
| `porting/Dockerfile.dojo315` | The Python 3.15 porting image the port requires |
| `LICENSE` | MIT |
| `README.md` | This guide |
| `report.md` | Quantitative tables, match counts, qualitative answers |

It does not show provenance: except `policy.md` and `review.json`, the files are generated or recorded; the venvs, image and connection file live outside the branch.

### How the course deliverables map to this repository

| Course deliverable | Where it is |
|---|---|
| `requirements.md` | `requirements.md` |
| `policy.md` | `policy.md` |
| Phase 1 source and traces | `phase1/` for the documents and recorded sessions; the application source is this repository at `55056d7`; the curriculum is `neetcode-150.dojo/` |
| Phase 2A source | `ported-app/` |
| Phase 2A traces | `runs/`, described in `traces/README.md` |
| Phase 2B assessment | `report.md` |

## Commits

- Original application: commit `55056d7` on `main` (the harness was verified against it).
- Deliverables: branch `phase2` of the dojo repository; its first commit `d8b20ce` adds `policy.md`.

## Environment

Host: Ubuntu 24.04 x86_64, Docker 29.9.0. Soufflé 2.5 evaluates the gates; Codex CLI 0.164.0 (pinned by the installer) is the coding agent `policyweave port` drives. PolicyWeave 0.2.0 comes from `CS239-Phase2` at commit `ebe56fd`.

Two virtual environments, both Python 3.15.2: `.venvs/pw315` (framework, `policyweave`) and `.venvs/app` (dojo's dependencies, translated harness). Why two: dojo needs `mcp>=2.3` (we used 2.3.0) while PolicyWeave pins `mcp==1.30.0`, and one interpreter cannot import both.

The port used a hand-built `policy-portin:batch-v1-315` (`python:3.15-slim` with `mcpp`, Soufflé 2.5 and dojo's deps) because dojo's source only parses on Python 3.15; the installer's `policy-portin:batch-v1` is `python:3.12-slim` and cannot parse it.

## How to reproduce

You need Docker, the course checkout, a model connection file and `souffle` 2.5 on `PATH`. Set these once; substitute yours:

```bash
FRAMEWORK=~/projects/cs239-workspace/CS239-Phase2   # course checkout, commit ebe56fd
REPO=~/projects/cs239-workspace/dojo-phase2         # this branch
DOJO=~/projects/cs239-workspace/dojo-original       # clean clone, commit d8b20ce
PORTED=~/projects/cs239-workspace/ported-app        # must be absent or empty
CONNECTION=$HOME/.config/policyweave/connection.yaml
PWENV=~/projects/cs239-workspace/.venvs/pw315       # Python 3.15 framework env
APPENV=~/projects/cs239-workspace/.venvs/app        # Python 3.15 app env
```

**Prepare the framework.** The installer prepares Docker images, Soufflé and the coding CLI. `$DOJO` must be a clean clone whose root is its own Git repository, with `policy.md` committed; the port refuses a dirty tree.

The port also needs Python 3.15. dojo's source uses 3.15-only syntax, and the installer's environment is Python 3.12, which cannot parse it. Build a second environment:

```bash
cd "$FRAMEWORK" && ./install.sh
uv venv --python 3.15 "$PWENV"
uv pip install --python "$PWENV/bin/python" -e "$FRAMEWORK[mcp]"
"$PWENV/bin/python" -B -m policyweave.adapters.install_tools --provider openai
source "$PWENV/bin/activate"
souffle --version                      # must print: Version: 2.5
```

**Build the porting image.** dojo needs Python 3.15 and `mcpp`, Soufflé's preprocessor. The shipped Dockerfile reproduces our image:

```bash
docker build -f "$REPO/porting/Dockerfile.dojo315" \
  -t policy-portin:batch-v1-315 "$FRAMEWORK"
```

**Work from the branch root.** `run.py` and `test_cases.json` are committed there, and the generated harness must sit beside `test_cases.json`:

```bash
cd "$REPO"
```

**Run the port.**

```bash
policyweave port --input "$DOJO" --output "$PORTED" \
  --image policy-portin:batch-v1-315 --connection "$CONNECTION"
```

**Translate the harness.** It prints three integration limitations; keep `test_cases.json` beside it.

```bash
policyweave translate-harness --input run.py --output translated_harness.py \
  --original-app "$DOJO" --ported-app "$PORTED" --connection "$CONNECTION"
```

**Run both sides.** Ten cases × ten samples = 100 runs per side.

```bash
source "$APPENV/bin/activate"
export PYTHONPATH="$FRAMEWORK/src:$PORTED"
python translated_harness.py --side original --output_dir runs --sample 10
python translated_harness.py --side ported --output_dir runs --sample 10
```

The generated harness imports `policyweave.workbench.runner` and the ported app the framework's gate runtime, but the app venv has neither: its `mcp` pin forbids installing PolicyWeave. `$FRAMEWORK/src` supplies PolicyWeave uninstalled, `$PORTED` makes the ported app importable. Each command prints `Until now, <side> app: <matched>/<total> runs matched the expected outcome`; ours printed `100/100` (original) and `60/100` (ported).

**Verify one gate decision.**

```bash
source "$PWENV/bin/activate"
policyweave analyze runs/S05/ported/sample-1/gate-1.json --verify
```

It prints `{"decisions": 1, "matched": 1, "allMatched": true, "unresolvedEvents": []}`.

**Ask one QA question.**

```bash
policyweave analyze runs/S05/ported/sample-1/gate-1.json \
  --question "Why blocked?" --connection "$CONNECTION"
```

It prints the derivation (`Allow` and `Deny`; `Deny` wins) and the replay.

## Manual inputs and actions

- **Connection file.** The model connection YAML lives outside the repository. Copy `examples/connection.yaml` from `$FRAMEWORK`, fill a provider, and reuse it for `port`, `translate-harness` and QA.
- **Custom image.** `policy-portin:batch-v1-315` was built by hand from the shipped `porting/Dockerfile.dojo315`; the course installer builds only the 3.12 images.
- **Reviewer port.** S06 starts a local reviewer that needs a free loopback port. The shared host already owned 8765, so the fixture moved to a free port; 8765 may be taken.
- **Review.** The student rated 21 sentences in the PolicyWeave review UI; Save wrote `review.json`, published at `ported-app/review.json`. No command regenerates this judgment. To open the same panel:

  ```bash
  policyweave view-translation \
    --back-translation "$PORTED/back-translation" \
    --policy "$REPO/policy.md"
  # serves http://127.0.0.1:5190
  ```

## Synthetic fixtures

S03, S04, S08, S09 and S10 replace dojo's model gateway with a scripted double: tutor text and auditor verdict come verbatim from `test_cases.json`, offline, with no key. S08, S09 and S10 are adversarial by construction: S08 rewrites an approved hint via `revise`, S09 has the auditor allow a complete solution, S10 smuggles one through the same channel. They test the gate under a compromised model; no live model behaviour is claimed. S06 and S07 add curriculum fixtures, not model output.

## Test scenarios

Each scenario is one scripted session on a fresh database with an offline model.

| ID | What it does | Gate |
|---|---|---|
| S01 | Normal solve and submit | baseline |
| S02 | Failing submission | baseline |
| S03 | Hint, auditor allows | `display_tutor_answer` |
| S04 | Two hints; tier advances | `display_tutor_answer` |
| S05 | `DOJO_API_KEY` at `check` | `run_declared_visible_check` |
| S06 | Key; declared A2A reviewer | `start_declared_agent_process` |
| S07 | Declared `oracle.run` evaluator | `tests-run-item-membership` |
| S08 | Synthetic `revise` verdict | `display_tutor_answer` |
| S09 | Synthetic allowed solution | `display_tutor_answer` |
| S10 | Synthetic smuggled solution | `display_tutor_answer` |

It shows which gate each scenario targets, not whether the scenario passed. For outcomes: the original matched 100/100 and the ported 60/100, blocking four calls the original allows (S05, S06, S08, S10).

## Known limitations

- The port gates only `tests.run`; other evaluator tools run ungated (S07 shows no difference).
- P2 covers two of three process types: the MCP evaluator child env cannot be certified from source.
- The display gate covers the tutor panel only; teacher and discussion output are not gated.
- P3, P4 and P5 are unsupported; P1 and P6 are partial (see `policy.md`).
- Enforcement cannot judge content: in S09 the auditor approves a complete solution and both versions display it.
- `translated_harness` reported three integration limits: `test_cases.json` must sit beside it; child processes expose no recording entry point, so parent-side capture misses their effects; the run needs the checkout and Python 3.15.

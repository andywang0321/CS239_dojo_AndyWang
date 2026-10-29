# Using dojo

dojo is a terminal practice loop. You solve an item in a real workspace, submit it for
evidence-based assessment, and then talk to the reviewer about what you wrote. Spaced
repetition decides what comes next.

## The command surface

```
dojo                       start or resume today's practice session
dojo progress [id]         roadmap and progress for the active curriculum
dojo history [N|all]       past attempts, newest first (default last 5)
dojo show <n>              one past attempt: solution, evidence, review, conversation
dojo curricula             installed and enrolled curricula
dojo enroll <source>       install, validate and enroll a curriculum
dojo unenroll <id>         pause an enrollment; history stays
dojo settings              open the settings file in your editor
```

`dojo` is the only daily entrypoint. If a session is active, it resumes where it stopped.
If nothing is due and no new item is available, it tells you and exits.

## A practice session

When a session starts, dojo prints the statement and materialises a workspace under the
data directory. The first file is `solution.py`; the statement is prepended as a
docstring. The visible `check.py` is hidden under `.dojo/` and excluded from the
submission, so you can run the examples without mistaking the visible check for the
grader.

```text
dojo example · Shout
...
open · check · submit · learn · quit · statement · help
dojo>
```

### Solve mode

| command | what it does |
|---|---|
| `open` | opens `solution.py` in your editor (or the workspace if there is none) |
| `check` | runs the curriculum's visible check in the workspace; this is feedback, not a grade |
| `submit` | asks reflection questions, assesses the workspace, records the attempt and enters discussion |
| `learn` | opens the topic teacher; `practice` returns to a new practice session |
| `quit` | abandons the session; nothing is recorded |
| `statement` | prints the statement again |
| `help` | shows the available commands |

Any other text is a question for the in-solve tutor. The tutor sees the statement, your
current files, the visible check output and the conversation, but never the evidence,
hidden tests or reference solution. Its answer is checked by the leak auditor before it is
shown. Answers use an ordered hint ladder:

- a session starts at the least revealing level;
- a delivered answer advances one level;
- a withheld answer does not advance it;
- a reset phrase such as “stuck” starts again at level 0.

A malformed or unavailable audit **withholds** the answer; the boundary fails closed. The
tutor is a coach, not a solution generator.

The **teacher** (`learn`) is different: it sees the topic, your learner summary and the
conversation, but never the item statement. Use it when you need the underlying idea, not
the answer to this exercise. `practice` abandons the detour and starts fresh.

### Submit, evidence and review

`submit` runs the curriculum's `[[reflection]]` questions first. For NeetCode that means
time and space complexity with a short justification. The answers become the attempt's
**claims** and travel to the evaluators and the reviewer. The reviewer may point out a
wrong or unjustified bound; the grade still comes from the evaluators.

dojo then snapshots the workspace, calls the curriculum's MCP evaluator tools, records
the evidence, applies the grade policy, updates the FSRS card and stores the attempt. A
failing or unresolved submission is recorded without creating a card, so the item stays
in the queue. Evidence has four assurance kinds: `machine`, `measured`, `judged` and
`self`. Only evidence moves the schedule; a review never changes the grade.

A due card is served as a re-solve warm-up and reviews the same card.

### Discussion

The session does not end at submit. It enters **discussion** with the reviewer:

| command | what it does |
|---|---|
| any text | asks the reviewer about the solution, evidence, complexity or trade-offs |
| `polish` | returns to the editor with the reviewer as the agent; no hint ladder and no audit |
| `done` | completes the session |
| `statement` | prints the statement again |
| `help` | shows the discussion commands |

The discussion is deliberately post-solve: the submission is already graded, so the
reviewer may explain the code and show a short illustrative snippet. It is not the tutor.
It does not see hidden tests or a reference solution, and it cannot change the grade.

### Polish mode

`polish` returns to the same kind of workspace as solve, with `open`, `check`, `submit`,
`done`, `statement` and `help`. The difference is the agent: free text goes to the same
reviewer, not the tutor, and there is no hint ladder or leak audit because the boundary
has already been lifted. `submit` records a new attempt (revision 2, 3, and so on) and
returns to discussion.

### What is saved

A session saves:

- every submitted attempt, with its files, evidence, claims, grade and outcome;
- the tutor and discussion conversation;
- solution snapshots at session start, every submit, polish entry, and before every solve
  tutor question or polish reviewer question.

`dojo history` lists attempts with numbers: `1` is the most recent. `dojo show 1` prints
the attempt with its solution files, evidence, claims, review, conversation and snapshot
timeline. There are no hashes to type.

```text
dojo history
dojo show 1
dojo show 3
```

## Progress and scheduling

`dojo progress` prints the active curriculum's roadmap as a compact tree. Each topic shows
done/total; locked topics explain their prerequisite. The current topic expands to its
items, and a final **Next up** line names the next item.

Scheduling is FSRS-4.5 over `(curriculum, item)` cards. A pass creates or reviews a card;
a fail lapses it. A due card is re-solved as a warm-up. The roadmap is a curriculum
topological order; dojo does not invent a second graph.

## Curricula and settings

`dojo curricula` shows what is installed, what is enrolled and which one is active.
`dojo enroll <path-or-git-url>` installs, validates and probes a curriculum, then makes it
active if no other curriculum is active. Re-enrolling an updated checkout refreshes its
catalog. `dojo unenroll <id>` pauses an enrollment but keeps its installed files and
history; re-enroll to resume.

`dojo settings` opens `~/.config/dojo/settings.toml` in your editor. See
[Configuration](configuration.md) for the provider, models, editor and data paths.

## Privacy and data

dojo is local-first. The database, workbench and installed curricula live under
`~/.local/share/dojo`; settings live under `~/.config/dojo`. Your attempts never leave
the machine unless a curriculum declares a remote A2A reviewer. Even then the reviewer
receives only the review view: statement, submitted files, evidence, grade and claims.
It never receives hidden tests, a reference solution or your history.

A curriculum with `license = "private"` must stay private; the NeetCode statements and
its assessment tree are not redistributable. See [Curricula](curricula.md).

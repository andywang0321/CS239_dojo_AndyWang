# Example episode — Revision 2 — set/loop solution

- **Initial input:** item `contains_duplicate`; learner writes a correct solution in the
  workspace, submits time/space claims, polishes once and resubmits.
- **Trajectory:** the raw `dojo show 2` output below: submitted solution, evaluator
  evidence, claims, advisory review, conversation if present, and snapshot timeline.
- **Expected outcome:** grade 3 (pass), an advisory review, and a saved attempt that is
  independent of the review.
- **Relevant policies:** P1, P2, P3, P4, P5, P7

## `dojo show 2`

```text
╭────────────────────────────────── attempt ───────────────────────────────────╮
│ attempt #2 · Contains Duplicate                                              │
│ curriculum: neetcode-150                                                     │
│ submitted: 2026-10-29 01:59                                                  │
│ grade: 3 (pass)                                                              │
│ revision: 2                                                                  │
╰──────────────────────────────────────────────────────────────────────────────╯
╭──────────────────────────────── solution.py ─────────────────────────────────╮
│ def contains_duplicate(nums: list[int]) -> bool:                             │
│     seen: set[int] = set()                                                   │
│     for value in nums:                                                       │
│         if value in seen:                                                    │
│             return True                                                      │
│         seen.add(value)                                                      │
│     return False                                                             │
│                                                                              │
╰──────────────────────────────────────────────────────────────────────────────╯
╭────────────────────────────────── evidence ──────────────────────────────────╮
│ ┏━━━━━━━━━━━━┳━━━━━━━━━━━┳━━━━━━━━━┳━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━┓ │
│ ┃ evaluator  ┃ assurance ┃ outcome ┃ summary                               ┃ │
│ ┡━━━━━━━━━━━━╇━━━━━━━━━━━╇━━━━━━━━━╇━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━┩ │
│ │ complexity │ measured  │ pass    │ time like the reference (0.97x);      │ │
│ │            │           │         │ space like the reference              │ │
│ │ oracle     │ machine   │ pass    │ 26/26 private cases passed            │ │
│ │ style      │ judged    │ pass    │ no advisory style flags               │ │
│ │ tests      │ machine   │ pass    │ 26/26 private cases passed            │ │
│ └────────────┴───────────┴─────────┴───────────────────────────────────────┘ │
╰──────────────────────────────────────────────────────────────────────────────╯
╭─────────────────────────────────── claims ───────────────────────────────────╮
│ time_complexity: O(n) average, one pass                                      │
│ space_complexity: O(n) for the set                                           │
╰──────────────────────────────────────────────────────────────────────────────╯
╭──────────────────── review · advisory, the grade stands ─────────────────────╮
│ Summary. Review of contains_duplicate in neetcode-150: grade 3 (pass); 4 of  │
│ 4 evaluator reports passed. The code reads as Arrays & Hashing and uses a    │
│ set for O(1) membership, the hashing tool this pattern expects. The main     │
│ opportunity: no explicit empty/short-input guard is visible; add one or show │
│ why the constraints make it unnecessary.                                     │
│                                                                              │
│ Strengths                                                                    │
│                                                                              │
│  • tests passed with machine assurance: 26/26 private cases passed           │
│  • oracle passed with machine assurance: 26/26 private cases passed          │
│  • complexity passed with measured assurance: time like the reference        │
│    (0.97x); space like the reference                                         │
│  • style passed with judged assurance: no advisory style flags               │
│  • Uses a set for O(1) membership, the hashing tool this pattern expects.    │
│                                                                              │
│ Improvements                                                                 │
│                                                                              │
│  • No explicit empty/short-input guard is visible; add one or show why the   │
│    constraints make it unnecessary.                                          │
│                                                                              │
│ Next steps                                                                   │
│                                                                              │
│  • Test the usual failure points for Arrays & Hashing: empty input and       │
│    duplicate values.                                                         │
│  • Move on to the next item; the recorded grade stands.                      │
│                                                                              │
│ Quality. 0.76 / 1                                                            │
╰──────────────────────────────────────────────────────────────────────────────╯
╭───────────────────────────── solution snapshots ─────────────────────────────╮
│ 2026-10-29 01:59 · solve · start · 1 file                                    │
│ 2026-10-29 01:59 · solve · submit · 1 file                                   │
│ 2026-10-29 01:59 · discussion · polish · 1 file                              │
│ 2026-10-29 01:59 · polish · submit · 1 file                                  │
│ 2026-10-29 01:59 · discussion · polish · 1 file                              │
│ 2026-10-29 01:59 · polish · submit · 1 file                                  │
╰──────────────────────────────────────────────────────────────────────────────╯
```

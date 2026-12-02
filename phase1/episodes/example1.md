# Example episode — Revision 3 — sorting solution

- **Initial input:** item `contains_duplicate`; learner writes a correct solution in the
  workspace, submits time/space claims, polishes twice, and resubmits.
- **Trajectory:** the raw `dojo show 1` output below: submitted solution, evaluator
  evidence, claims, advisory review, conversation if present, and snapshot timeline.
- **Expected outcome:** grade 3 (pass), an advisory review, and a saved attempt that is
  independent of the review.
- **Relevant policies:** P1, P2, P3, P4, P5, P7

## `dojo show 1`

```text
╭────────────────────────────────── attempt ───────────────────────────────────╮
│ attempt #1 · Contains Duplicate                                              │
│ curriculum: neetcode-150                                                     │
│ submitted: 2026-10-29 01:59                                                  │
│ grade: 3 (pass)                                                              │
│ revision: 3                                                                  │
╰──────────────────────────────────────────────────────────────────────────────╯
╭──────────────────────────────── solution.py ─────────────────────────────────╮
│ def contains_duplicate(nums: list[int]) -> bool:                             │
│     ordered = sorted(nums)                                                   │
│     return any(left == right for left, right in zip(ordered, ordered[1:]))   │
│                                                                              │
╰──────────────────────────────────────────────────────────────────────────────╯
╭────────────────────────────────── evidence ──────────────────────────────────╮
│ ┏━━━━━━━━━━━━┳━━━━━━━━━━━┳━━━━━━━━━┳━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━┓ │
│ ┃ evaluator  ┃ assurance ┃ outcome ┃ summary                               ┃ │
│ ┡━━━━━━━━━━━━╇━━━━━━━━━━━╇━━━━━━━━━╇━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━┩ │
│ │ complexity │ measured  │ fail    │ time unresolved (1.74x); space like   │ │
│ │            │           │         │ the reference                         │ │
│ │ oracle     │ machine   │ pass    │ 26/26 private cases passed            │ │
│ │ style      │ judged    │ pass    │ 1 advisory style flag(s)              │ │
│ │ tests      │ machine   │ pass    │ 26/26 private cases passed            │ │
│ └────────────┴───────────┴─────────┴───────────────────────────────────────┘ │
╰──────────────────────────────────────────────────────────────────────────────╯
╭─────────────────────────────────── claims ───────────────────────────────────╮
│ time_complexity: O(n log n) for sorting                                      │
│ space_complexity: O(n) for the sorted copy                                   │
╰──────────────────────────────────────────────────────────────────────────────╯
╭──────────────────── review · advisory, the grade stands ─────────────────────╮
│ Summary. Review of contains_duplicate in neetcode-150: grade 3 (pass); 3 of  │
│ 4 evaluator reports passed. The code reads as Arrays & Hashing and sorts     │
│ when the ordering is the cheaper invariant. The main opportunity is the      │
│ complexity result: time unresolved (1.74x); space like the reference.        │
│                                                                              │
│ Strengths                                                                    │
│                                                                              │
│  • tests passed with machine assurance: 26/26 private cases passed           │
│  • oracle passed with machine assurance: 26/26 private cases passed          │
│  • style passed with judged assurance: 1 advisory style flag(s)              │
│  • Sorts when the ordering is the cheaper invariant.                         │
│  • Annotates the function signatures, which makes the contract explicit.     │
│                                                                              │
│ Improvements                                                                 │
│                                                                              │
│  • complexity reported fail: time unresolved (1.74x); space like the         │
│    reference. Fix the failing behaviour and resubmit.                        │
│  • The stated time complexity O(n log n) for sorting is not corroborated by  │
│    the complexity evidence: time unresolved (1.74x); space like the          │
│    reference                                                                 │
│  • No explicit empty/short-input guard is visible; add one or show why the   │
│    constraints make it unnecessary.                                          │
│                                                                              │
│ Next steps                                                                   │
│                                                                              │
│  • Fix the complexity finding and resubmit.                                  │
│  • Test the usual failure points for Arrays & Hashing: empty input and       │
│    duplicate values.                                                         │
│  • Move on to the next item; the recorded grade stands.                      │
│                                                                              │
│ Quality. 0.71 / 1                                                            │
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

# Tools

All names below are actual MCP tool names exposed by the curriculum's stdio evaluator
server (`neetcode_dojo.server`). Every tool accepts one `request` object and returns an
`assessment.v1` `AssessmentResult` (`contract`, `outcome`, `score`, `summary`, `details`).

assess.tests: Input: `assessment.v1` request (`curriculum`, `item`, `files`, `claims`). Output: private-case correctness evidence with per-case details.
assess.oracle: Input: `assessment.v1` request. Output: independent machine evidence from the item's brute-force oracle.
assess.complexity: Input: `assessment.v1` request. Output: measured growth evidence from the paired profiler/reference, or an unresolved/error result.
assess.style: Input: `assessment.v1` request. Output: advisory radon/ruff style findings.
variant: Input: `VariantRequest` (the assessment request plus optional `mode` and `history`). Output: a re-solve task spec or re-derived inputs with no answers.
grade: Input: `GradeRequest` (assessment request plus `evidence`). Output: grade 1–4 with rationale and claim checks in the result details.

`variant` and `grade` are declared in the manifest but are not attached to item
evaluators in this curriculum; they remain implemented and callable over MCP.

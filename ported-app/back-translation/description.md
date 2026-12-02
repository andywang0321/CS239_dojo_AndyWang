# Added enforcement

## Catalog membership before tests.run

Records: At assessment entry, snapshots resolved evaluator tool names from all supplied curriculum items matching request.item, skipping unknown evaluator IDs. Before tests.run through client.call_tool, reads the evaluator tool and attaches that catalog to the same request. Records the result after return.

Rules: Allow requires evaluator tool tests.run and at least one tests.run catalog entry on the same request. Missing assessment context, an unmatched item or no resolved declaration prevents Allow and derives Deny(error), suppressing dispatch and returning an assessment error. Other evaluator names run directly without this check.
Membership matches tool names, so any supplied tests.run evaluator qualifies even when its ID was not declared for the item. Duplicate item IDs combine their tools; duplicate evaluator IDs use the last entry. The supplied catalog is the authority used; enrollment, installed version, session, evaluator arguments and target server are unchecked.
Only the wrapped evaluator path is gated. MCP opening/listing already occurred; outside calls and SDK child environments are uncovered. The catalog snapshot is scoped to that assessment. Allowed dispatch still relies on the app's MCP execution, timeout and result parsing and can return an assessment error.

## Exclude DOJO_API_KEY from child environments

Records: Before wrapped agent Popen and visible-check run calls, copies the explicit env mapping, records every key and passes that same copy onward. Agent env comes from parent env plus overrides at host construction; checks copy current parent env with PYTHONPATH adjusted. Values are not recorded; callback results are observed afterward.

Rules: Both actions derive Allow unconditionally. Any key exactly equal to case-sensitive DOJO_API_KEY also derives Deny(OSError), overriding Allow and preventing process creation even for an empty value. An empty mapping is permitted. Missing env raises KeyError; None or a non-mapping raises ValueError before the gate, rather than counting as an empty observation.
A policy refusal becomes an agent startup failure string or a visible-check result with exit_code=-1, empty stdout, an error in stderr and timed_out=False. Otherwise the native call runs; native OSError and TimeoutExpired pass to existing recovery. Permission does not establish readiness or a passing check.
Only the installed agent/workspace Popen/run aliases enforce exclusion. Other subprocess entry points, editor/installer/example-server launches, SDK MCP launches and descendants are uncovered. Already reachable agents and agents without commands skip the gate. Other key names, credentials and secret contents remain unrestricted; commands and working directories are unchecked.

## Match displayed text to the audited answer

Records: After audit returns, records the stripped model candidate supplied to it. After tutor ask returns, stores its result with the most recent audit from that ask. Before ui.agent.answer renders, reads the same-context pending result text and audit candidate, and takes caller text as a request input.

Rules: Caller text, pending tutor result text and audited candidate must match exactly on the same display request, without normalization. This condition combines with the auditor-approval and hint-index requirements to derive Allow. Missing evidence, unequal strings or failure of either other requirement leaves no Allow and derives Deny(withheld), suppressing the panel and returning None.
Each new ask clears prior pending evidence. Every display attempt consumes its slot before evaluation, even if malformed or refused; a second attempt cannot reuse it. Only the most recent audit within that ask counts. Refusal does not undo the tutor turn and advanced session already saved before display; successful printing also returns None.
Only the decorated tutor answer panel is guarded. Teacher/discussion panels, withheld reasons, model inputs, tool results, logs and saved tutor turns remain unrestricted. Equality does not inspect content, auditor prompts or lineage, or bind task/session/curriculum IDs or model identity. The delivered flag supplies no permission.

## Auditor approval before tutor display

Records: The auditor selected from supplied curriculum and settings calls its chat backend and parses the returned verdict. After audit completion, records the final verdict when present within the pending tutor ask. Before ui.agent.answer, reads that verdict on the display request.

Rules: The same display request must contain auditor verdict allow, together with the text-association and hint-index requirements. A missing audit/result/verdict, revise, block or failure of either other requirement prevents Allow and derives Deny(withheld), suppressing display and returning None. Callback completion or delivered status cannot substitute for approval.
The app's auditor parsing validates JSON and accepts allow/revise/block. An unusable response with a reply gets one retry; failure without a reply gets none. The gate trusts the final returned judgment without independent leak detection or verification of auditor identity or authority. It runs after both model calls, leaving their request contents unrestricted.
The original tutor can mark revise as delivered and save it with session advancement. Display still refuses revise, even if revised text equals the candidate; that refusal does not undo those writes. Pending-evidence consumption and the uncovered rendering and storage paths follow the text-association requirement.

## Match the displayed hint index

Records: After tutor ask returns, retains its result level in the pending result. Before ui.agent.answer renders, copies that level as the selected zero-based hint index and reads the caller's separate level argument. The caller's level_name is passed to rendering without entering the equality check.

Rules: The caller's index must equal the pending result index on the same display request. Both must be canonical signed int64 values from -2^63 through 2^63-1 inclusive, with no leading plus or noncanonical leading zeros. Invalid numeric data raises a validation error before rendering, rather than the normal withheld refusal.
Equality combines with the text-association and auditor-approval requirements to derive Allow. A valid mismatch, missing pending level or failure of another display requirement prevents Allow and derives Deny(withheld), suppressing the panel and returning None. Pending-evidence consumption follows the text-association requirement.
The app's existing producer resets to 0 if any configured marker is a substring of the lowercased question; otherwise it clamps the session level to [0, len(policy.levels)-1]. The added gate only compares results: any equal valid int64 values can pass. It does not enforce nonnegativity, the configured upper bound, reset/advancement, persistence, session ownership or the displayed level name.

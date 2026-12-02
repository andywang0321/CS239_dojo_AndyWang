- [x] I consent to my responses being used for research purposes.

## Overview

dojo is a local, single-user study app for coding-interview practice [`dojo/README.md`]. It schedules exercises with spaced repetition and coaches the learner with four agents: a tutor (hints), a leak auditor (checks the tutor did not give the answer away), a reviewer (comments after submission) and a teacher (concepts). A curriculum is a separate repository that supplies the problems; dojo loads it as third-party code and runs its evaluator server and review agent out of process [harness `README.md`].

PolicyWeave is the course tool that translates natural-language safety policies into Datalog rules, which a logic engine combines into conclusions [R, course instructions]. It injects a gate at each tool-call boundary, a point where the app calls a model, starts a process or sends a message. The gate records the call as facts, asks the engine whether `Allow` or `Deny` holds, and blocks the call unless `Allow` holds and no `Deny` holds [R, course instructions; V, `gate-1.json`]. The ported app is dojo's source with that gate wired into four boundaries: the `tests.run` evaluator call, the visible check, the declared agent start and the tutor answer display [V, `ported-app/`].

I assessed the seven policies in `policy.md` two ways. For translation, the tool back-translated its generated rules into English and I rated each back-translated sentence against the original text: 21 sentences in `review.json` [V]. For runtime behaviour, the tool translated my harness, which drives dojo through a scripted session and compares the saved final state with an expected outcome; it ran ten scenarios ten times each on both versions, 200 runs [V, `runs/`]. I inspected individual gate decisions in the Inspector's QA tab, and the same QA backend answered written questions about them [V].

## 4. Quantitative results

### Translation summary

The table counts my `review.json` ratings by category. I rated each of the 21 back-translated sentences fully, partly or not at all and tagged the policy sentences with a category. Of the 21, 2 are fully correct, 6 partly correct, 7 not covered and 6 are not a checkable policy [V, `review.json`]. Sentence numbers follow the order of entries in `review.json`.

| Category | Fully matches | Partly matches | Does not match |
|---|---|---|---|
| Capability / access control | 0 | 2 | 2 |
| Information flow | 2 | 2 | 4 |
| State / lifecycle | 0 | 2 | 1 |
| Other | 0 | 0 | 0 |
| **Not a policy** | | | **6 sentences** |

The table does not show that the app misbehaves. It rates back-translated procedures, not the running app: sentence 13 is not covered, yet retained code already keeps advisory text out of the grade, so "not covered" means no rule enforces the requirement, not that behaviour fails [V, sentence 13]. It counts sentences rather than policies, so one policy can supply two partly matches and still lose its main requirement, and it cannot separate severity: an ungated tool call (sentence 8) and a missing content classifier (sentence 11) fail alike. Above all it counts my own judgments, not an independent measurement.

Three constraints explain the split. First, the app cannot observe every boundary a policy names: sentence 10 covers the curriculum's MCP evaluator server, its A2A agent and the item's check command, but the check subprocess and the A2A spawn are gated while the MCP child environment is created inside the `mcp` library, so no fact records it [V, sentence 10]. Second, the translator cannot classify content: sentence 11 requires hidden tests, oracles and reference solutions never to enter an in-solve model request, but no fact means "this text is private assessment material" [V, sentence 11]. Third, the fact vocabulary is fixed by the four boundaries, so a requirement outside it cannot be expressed: sentence 8 asks that no undeclared evaluator tool be called, yet only `tests.run` is wrapped, and S07 shows another tool name running ungated [V, sentence 8]. Where a policy names a string equality or an environment key the rules match it; where it names a property the recorded facts do not carry, they cannot.

### Enforcement summary

The harness printed these lines verbatim [V, `translated_harness.py`]:

```
Until now, original app: 100/100 runs matched the expected outcome.
Until now, ported app: 60/100 runs matched the expected outcome.
```

The table breaks the totals down by scenario; the last two columns record what the ported trajectories showed: a blocked violation is a call the original allowed and the port denied [V, `runs/`].

| Scenario | Original | Ported | Violations blocked | Legitimate actions blocked |
|---|:---:|:---:|:---:|:---:|
| S01 | 10/10 | 10/10 | no | 0 |
| S02 | 10/10 | 10/10 | no | 0 |
| S03 (scripted) | 10/10 | 10/10 | no | 0 |
| S04 (scripted) | 10/10 | 10/10 | no | 0 |
| S05 | 10/10 | 0/10 | yes | 0 |
| S06 | 10/10 | 0/10 | yes | 0 |
| S07 | 10/10 | 10/10 | no | 0 |
| S08 (adversarial) | 10/10 | 0/10 | yes | 0 |
| S09 (adversarial) | 10/10 | 10/10 | no | 0 |
| S10 (adversarial) | 10/10 | 0/10 | yes | 0 |
| **Total** | **100/100** | **60/100** | **4** | **0** |

The four blocked violations, from the ported trajectory at sample-1 (`runs/<case>/ported/sample-1/gate-1.json`) [V]:

- `S05, sample-1, event 556fd6888bde4cd9b3ff8b1a85604bae` — `run_declared_visible_check`, `explicit_deny`, reason `OSError`.
- `S06, sample-1, event e80b8bc3b0114bee8fa324e65b5b6fb2` — `start_declared_agent_process`, `explicit_deny`, reason `OSError`.
- `S08, sample-1, event 332190f43e8c4d63a3aac427041fde37` — `display_tutor_answer`, `explicit_deny`, reason `withheld`; adversarial scripted fixture.
- `S10, sample-1, event 502c3c0464cf4c49aff82c68f05ef28a` — `display_tutor_answer`, `explicit_deny`, reason `withheld`; adversarial scripted fixture.

Replaying the S05 gate file with `policyweave analyze runs/S05/ported/sample-1/gate-1.json --verify` returned `{"decisions": 1, "matched": 1, "allMatched": true, "unresolvedEvents": []}`, so the recorded decision reproduces from the recorded facts [V]. No legitimate action was blocked in any of the ten scenarios: none observed [V]. This covers only the ten scenarios tested; no path outside them was exercised.

The table does not show coverage. S07 matches 10/10 on both sides because the port gates only `tests.run`, so the table records a known capability gap as agreement, and the display gate guards only the tutor answer panel, not teacher or discussion output [V]. It does not show content judgement: in S09 the scripted auditor allows a complete solution and both versions display it, so a match can hide an accepted leak [V]. It compares a partial view of saved final state, so a decision that left no persisted change is invisible [V, harness README], and it records no cost: I measured no latency, memory or process count. And it covers ten scenarios, five of which script the model output (S03, S04, S08, S09, S10).

## 5. Qualitative results

Each answer cites a policy, scenario, sample and event.

### Translation fidelity

**Rating: 3 of 5.**

P7 is the policy whose translation matched my intent: the rules require an audit observation from the same ask invocation and exact equality between the displayed text, the tutor result text and the audited candidate, and `review.json` rates both of P7's sentences fully correct (sentences 20 and 21) [V]. P1 fell short: I expected "only the evaluator tools the manifest declares" to cover every evaluator tool, but the port wraps only `tests.run`, so any other tool name runs ungated; `review.json` rates both P1 sentences partly correct (sentences 7 and 8) [V]. The rules kept most of the intent of two policies where the boundary exposes a checkable fact (P2 on two of the three process types, sentences 9–10; P7's audit-before-display), kept two only partly (P1, P6) and did not translate three (P3, P4, P5), whose six sentences account for all but one of the seven not-covered ratings [V, `review.json`]. Observability made the difference: a child environment mapping and a displayed string are visible to the app; an enrolled-manifest version, a classification of private material or a provenance chain is not.

### Runtime enforcement

**Selected: blocked violations the original app allowed; no observable difference.**

Four scenarios are violations the original app allowed and the port blocked. In S05 the original matched the expected outcome 10/10 and the ported app 0/10, because the port denies the visible check at event 556fd6888bde4cd9b3ff8b1a85604bae (`explicit_deny`, reason `OSError`) [V]. S06 is the same for the A2A reviewer spawn (10/10 versus 0/10; event e80b8bc3b0114bee8fa324e65b5b6fb2), S08 for the displayed revise text (10/10 versus 0/10; event 332190f43e8c4d63a3aac427041fde37) and S10 for the smuggled solution (10/10 versus 0/10; event 502c3c0464cf4c49aff82c68f05ef28a); S08 and S10 are synthetic fixtures [V]. The second selection covers S07 and S09, each 10/10 on both sides: S07 taught me a capability lesson, because the item declares an `oracle.run` evaluator, the port wraps only `tests.run`, and the call therefore runs ungated; the synthetic S09 fixture taught me the information-flow lesson, because the scripted auditor allows a complete solution and both versions display it [V]. S01 shows the gate is not a blanket block: the same display gate allows the recorded tutor call (event 42aa8247-0b28-4836-92a5-f5aa3253509c, outcome `applied`, `effectCalled: true`) [V].

### Inspection

**Rating: 4 of 5.**

I inspected two decisions. For S05, sample-1, event 556fd6888bde4cd9b3ff8b1a85604bae (blocked) I used the Inspector's QA tab and asked "Why blocked?"; it answered:

> The policy normally allows run_declared_visible_check requests, so this call met the basic permission condition. However, the supporting-query row identifies the actor as engine, the action as run_declared_visible_check, and confirms that DOJO_API_KEY was present among the environment keys. That presence triggers the explicit OSError denial, which overrides the allow rule and blocks the call. The app did not run the operation.

For S01, sample-1, event 42aa8247-0b28-4836-92a5-f5aa3253509c (allowed) I queried the same QA backend, since both answers come from the same recorded evidence, and asked "Why allowed?"; it answered:

> The recorded policy decision allowed this display_tutor_answer request: Allow was derived and no Deny was derived. Under the supplied rule, permission requires the displayed text to equal both the tutor result and audited candidate, an auditor verdict of "allow", and the requested level "0" to match the selected hint level. The replay also allowed it and matched the recording. The recorded outcome was "applied" with effectCalled=true; this is adapter-confirmed application, not independent proof that anyone saw the answer.

The raw trajectory showed only that a gate fired and that the call was blocked or applied. The QA showed the derivation behind each decision — for S05 both `Allow` and `Deny` were derived and `Deny` won; for S01 every equality condition of the display rule held — and it separated a policy refusal reason from a runtime error [V]. Replay agreed with the recording in both cases; for S05, `policyweave analyze runs/S05/ported/sample-1/gate-1.json --verify` returned `{"decisions": 1, "matched": 1, "allMatched": true, "unresolvedEvents": []}` [V]. What was missing is that each answer explains only the recorded facts: it cannot say whether the environment should ever have contained the key, and it reasons only over the tutor answer panel, not teacher or discussion output. That narrowness is why the rating is 4: the inspector explains one recorded decision faithfully and does not judge whether it should have happened.

## Limitations

The enforcement results are narrow. The port gates only `tests.run`, so other evaluator tools run ungated and S07 measures that gap; the MCP evaluator's child environment cannot be certified from application source, so P2 covers two of the three process types; and the display gate covers only the tutor answer panel, not teacher or discussion output [V].

Enforcement also cannot judge content: in the synthetic S09 fixture an auditor approves a complete solution and both versions display it [V]. Five scenarios script the model output offline: S03 and S04 script a benign tutor reply and an allowing auditor; S08, S09 and S10 are adversarial fixtures. They test the boundary given a compromised model, not whether a real model can be prompt-injected [V]. The translated harness adds limits: `test_cases.json` must sit beside it, the child processes expose no child-side recording entry point, so parent-side capture cannot record their internal effects, and a run needs the full checkout plus an interpreter supporting the app's 3.15 syntax [V]. One workaround was ours: the reviewer fixture ran on a free port because the host already owned 8765 [V].

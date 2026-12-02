# Policies

These are the requirements dojo is intended to satisfy. dojo runs a curriculum it did not
write: the curriculum supplies an MCP evaluator server, an A2A agent, prompt files, a hint
policy and an item workspace. dojo's enforcement notes name the mechanism currently used; a
requirement remains a requirement even where enforcement is partial.

## P1. Evaluator invocation is bounded by the manifest

The engine may invoke only the evaluator tools that the enrolled curriculum declares for the current item.
A curriculum must not be able to make the engine call an evaluator tool that its manifest does not declare.

## P2. Curriculum processes do not receive the provider credential

The provider credential is read by the engine from the environment and must not be passed into the environment of any process the engine starts on a curriculum's behalf.
This covers the curriculum's MCP evaluator server, its A2A agent process and the item's declared check command.

## P3. Private assessment material stays out of in-solve context

Hidden tests, oracles, reference solutions and the private assessment tree must never appear in an in-solve agent's model request.
The same material must never be written into the learner's workspace.

## P4. Advisory output has no authority over records

A review, a discussion turn or a tutor answer must never be an input to a recorded grade, an evidence row or the FSRS card update.
Only curriculum evaluator evidence and the curriculum's declared grade policy determine those records.

## P5. A submission leaves the machine only to a declared agent

A submission, its files or its evidence may be sent to another agent only when the enrolled manifest declares that agent for the review capability.
An agent endpoint that the enrolled manifest does not declare must never receive a submission.

## P6. The hint tier advances only on a delivered answer

The in-solve tutor may answer only at the learner's current hint tier.
A delivered answer advances the tier by at most one.
A withheld answer does not advance the tier, and a reset marker returns the tier to the first level.

## P7. A tutor answer reaches the learner only after the leak auditor allows it

An in-solve tutor answer must be reviewed by the leak auditor before it is shown to the learner.
An answer that the auditor does not explicitly allow must be withheld from the learner.

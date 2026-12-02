"""The LLM agents: typed context in, one audited gateway call out.

`spec` resolves a curriculum capability into a system prompt, a model and (for the
tutor) a hint policy. `context` defines what each role may see and builds the messages.
`tutor`, `teacher`, `reviewer` and `audit` are the four use cases; `request` owns the
role budgets and the prompt fingerprint; `defaults` holds the subject-agnostic prompts.
"""

# Operating Principles

1. Deterministic preprocessing precedes LLM reasoning: file discovery, parsing, secret redaction, and initial triage execute in deterministic Python code.
2. Single-model residency: load at most one local LLM in RAM at a time (`keep_alive=0`) to respect 8 GB host constraints.
3. Cross-family verification: the Verification Agent must run on a distinct model family from the Investigation Agent.
4. Bounded iteration: at most one `REVISE` cycle between Investigation and Verification.
5. Fail-closed mode separation: `analyze` must fail explicitly if Ollama is unavailable and never silently substitute mock responses.
6. Episodic memory is contextual only: past incidents may guide hypotheses but never substitute for current incident evidence.

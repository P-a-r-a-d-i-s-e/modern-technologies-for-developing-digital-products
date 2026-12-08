# Evidence Policy

1. Every factual assertion in timelines, root causes, and postmortems must include at least one `[EV-XXXX]` identifier present in `evidence.json`.
2. Missing or unparseable timestamps must be preserved as `null` with `timestamp_issue` recorded; never synthesize missing timestamps.
3. Secrets (API keys, bearer tokens, passwords, connection strings) must be redacted before model prompts and telemetry persistence.
4. Contradictory evidence must be retained explicitly in `contradicting_evidence_ids` and `Unresolved Questions`.
5. If verification fails or evidence is insufficient after one bounded retry, emit an `INCONCLUSIVE` postmortem.

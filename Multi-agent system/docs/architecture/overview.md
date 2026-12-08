# Architecture Overview

Incident Analyst implements a deterministic-first, evidence-bound multi-agent pipeline orchestrated by `langgraph.graph.StateGraph`.

## Pipeline Stages
1. **Incident Intake & Parsing:** Safe file discovery (`loader.py`), deterministic parsers (`parsers.py`) for `.log`, `.txt`, `.json`, `.csv`, `.md`, secret redaction (`redaction.py`), and `EV-XXXX` Evidence Registry creation (`normalizer.py`).
2. **Deterministic Triage:** Transparent rule engine (`triage/rules.py`) without an LLM.
3. **Investigation Agent (`qwen3:0.6b`):** Reconstructs timeline and root-cause hypotheses strictly citing `[EV-XXXX]` records.
4. **Verification Agent (`granite3.3:2b`):** Cross-family audit + deterministic `validate_evidence_references` check.
5. **Bounded Routing:** `PASS` -> Postmortem Agent; `REVISE` (if `retry_count == 0`) -> one Investigator retry; `INSUFFICIENT_EVIDENCE` or exhausted retry -> Inconclusive Postmortem.
6. **Report Validation & Output:** Verifies all 15 sections and 100% of cited `EV-XXXX` IDs before writing `postmortem.md`, `analysis.json`, `evidence.json`, and `execution.json`.

## Diagrams
- C4 Diagrams (7): `docs/diagrams/rendered/c4_01_*.png` through `c4_07_*.png`
- Sequence Diagrams (3): `docs/diagrams/rendered/seq_01_*.png` through `seq_03_*.png`

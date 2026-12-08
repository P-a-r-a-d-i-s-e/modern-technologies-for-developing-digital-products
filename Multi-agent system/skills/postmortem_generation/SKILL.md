---
name: postmortem_generation
description: Structured 15-section postmortem synthesis and deterministic output validation.
---

# Skill: Postmortem Generation

## Purpose
Compile a verified `PostmortemResult` conforming to `POSTMORTEM_STANDARD.md` and validate all sections and evidence links.

## Inputs
- `investigation_result`, `verification_result`, `triage_result`, `evidence_records`.

## Procedure
1. Generate all 15 mandatory sections in exact order.
2. Insert `[EV-XXXX]` references for every factual statement.
3. Mark missing fields explicitly as `Unknown`, `Not provided`, or `Not established`.
4. If `verification_result.status != "PASS"`, mark the report `INCONCLUSIVE` and list remaining gaps.
5. Persist outputs via `write_postmortem` and run `validate_evidence_references`.

## Constraints
- Never introduce new causes, metrics, or remediation steps not present in verified analysis.
- Only write inside the designated report output directory.

## Output Schema
- `PostmortemResult` and `ValidationResult`.

## Completion Criteria
- All 15 sections present, 100% of cited evidence IDs valid, and `postmortem.md`, `analysis.json`, `evidence.json`, `execution.json` written.

---
name: evidence_validation
description: Cross-family verification of citations, timeline consistency, contradictions, and unsupported claims.
---

# Skill: Evidence Validation

## Purpose
Independently audit `InvestigationResult` using a distinct LLM family plus deterministic ID checks to prevent hallucinations.

## Inputs
- `investigation_result`, `evidence_records`, `retry_count`.

## Procedure
1. Execute `validate_evidence_references` to detect any nonexistent `evidence_id`.
2. Audit every timeline entry and hypothesis for unsupported claims or fabricated impact numbers.
3. Check whether competing hypotheses or contradicting evidence were ignored.
4. Emit `PASS`, `REVISE` (if fixable and `retry_count == 0`), or `INSUFFICIENT_EVIDENCE`.

## Constraints
- Must execute on a different model family than the Investigation Agent.
- Never approve claims that present `unknown` facts as `confirmed`.

## Output Schema
- `VerificationResult`.

## Completion Criteria
- Explicit verification verdict with deterministic `invalid_evidence_ids` and actionable `required_changes`.

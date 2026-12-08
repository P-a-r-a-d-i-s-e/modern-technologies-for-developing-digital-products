---
name: timeline_reconstruction
description: Chronological reconstruction of incident events with explicit handling of missing or out-of-order timestamps.
---

# Skill: Timeline Reconstruction

## Purpose
Order confirmed incident events chronologically while explicitly disclosing missing, unparseable, or conflicting timestamps.

## Inputs
- `evidence_records`: Redacted Evidence Registry entries.
- `triage_result`: Deterministic triage classification and anomaly count.

## Procedure
1. Call `search_evidence` to filter error, warning, alert, and deployment records.
2. Group events with valid ISO-8601 timestamps into chronological sequence.
3. Isolate events with `timestamp_issue` or `timestamp is None` into unresolved timeline notes.
4. Assign certainty (`confirmed`, `likely`, `unknown`) and attach `[EV-XXXX]` citations to every entry.

## Constraints
- Never fabricate or interpolate missing timestamps.
- Preserve contradictory timestamps across services.

## Output Schema
- `list[TimelineItem]` inside `InvestigationResult`.

## Completion Criteria
- Every timeline item cites at least one existing `evidence_id` and no unverified timestamps are invented.

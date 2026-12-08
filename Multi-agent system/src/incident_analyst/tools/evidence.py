from typing import Any

from incident_analyst.ingestion.normalizer import build_evidence_registry, normalize_raw_events
from incident_analyst.schemas import EvidenceRecord, NormalizedEvent


def normalize_events(
    raw_records: list[dict[str, Any]],
    max_events: int = 500,
) -> tuple[list[NormalizedEvent], list[EvidenceRecord], int]:
    normalized, truncated = normalize_raw_events(raw_records, max_events=max_events)
    evidence = build_evidence_registry(normalized)
    return normalized, evidence, truncated


def search_evidence(
    evidence_records: list[EvidenceRecord],
    query: str = "",
    severity: str | None = None,
    service: str | None = None,
    limit: int = 25,
) -> list[EvidenceRecord]:
    q = query.strip().lower()
    results: list[EvidenceRecord] = []
    for rec in evidence_records:
        if severity and (rec.severity or "").upper() != severity.upper():
            continue
        if service and (rec.service or "").lower() != service.lower():
            continue
        if q and q not in rec.excerpt.lower() and q not in (rec.service or "").lower():
            continue
        results.append(rec)
        if len(results) >= limit:
            break
    return results


def validate_evidence_references(
    cited_ids: list[str],
    evidence_records: list[EvidenceRecord],
) -> tuple[list[str], list[str]]:
    valid_set = {rec.evidence_id for rec in evidence_records}
    valid: list[str] = []
    invalid: list[str] = []
    for eid in cited_ids:
        if eid in valid_set:
            if eid not in valid:
                valid.append(eid)
        else:
            if eid not in invalid:
                invalid.append(eid)
    return valid, invalid

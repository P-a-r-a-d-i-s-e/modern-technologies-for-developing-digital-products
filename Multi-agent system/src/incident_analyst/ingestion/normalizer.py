from typing import Any

from incident_analyst.ingestion.redaction import redact_secrets
from incident_analyst.schemas import EvidenceRecord, NormalizedEvent


def normalize_raw_events(
    raw_records: list[dict[str, Any]],
    max_events: int = 500,
) -> tuple[list[NormalizedEvent], int]:
    events: list[NormalizedEvent] = []
    truncated = max(0, len(raw_records) - max_events)
    for idx, rec in enumerate(raw_records[:max_events], start=1):
        clean_msg, msg_redactions = redact_secrets(str(rec.get("message", "")))
        clean_meta: dict[str, str] = {}
        meta_redactions = 0
        for key, val in dict(rec.get("metadata", {})).items():
            clean_val, count = redact_secrets(str(val))
            clean_meta[str(key)] = clean_val
            meta_redactions += count

        events.append(
            NormalizedEvent(
                event_id=f"EV-{idx:04d}",
                source_file=str(rec["source_file"]),
                source_locator=str(rec["source_locator"]),
                timestamp=rec.get("timestamp"),
                raw_timestamp=rec.get("raw_timestamp"),
                timestamp_issue=rec.get("timestamp_issue"),
                service=rec.get("service"),
                severity=rec.get("severity"),
                event_type=str(rec.get("event_type", "log")),
                message=clean_msg,
                metadata=clean_meta,
                redaction_count=msg_redactions + meta_redactions,
            )
        )
    return events, truncated


def build_evidence_registry(events: list[NormalizedEvent]) -> list[EvidenceRecord]:
    return [
        EvidenceRecord(
            evidence_id=ev.event_id,
            source_file=ev.source_file,
            source_locator=ev.source_locator,
            timestamp=ev.timestamp,
            timestamp_issue=ev.timestamp_issue,
            service=ev.service,
            severity=ev.severity,
            event_type=ev.event_type,
            excerpt=ev.message[:400],
            metadata=ev.metadata,
        )
        for ev in events
    ]

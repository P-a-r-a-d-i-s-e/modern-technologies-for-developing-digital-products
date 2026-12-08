from incident_analyst.schemas import EvidenceRecord, NormalizedEvent
from incident_analyst.tools.evidence import validate_evidence_references
from incident_analyst.triage.rules import run_deterministic_triage


def test_deterministic_triage_db_overload() -> None:
    events = [
        NormalizedEvent(
            event_id="EV-0001",
            source_file="db.log",
            source_locator="line:1",
            timestamp="2026-11-28T10:00:00+00:00",
            service="orders-db",
            severity="ERROR",
            event_type="log",
            message="too many connections on orders-db pool exhausted",
        ),
        NormalizedEvent(
            event_id="EV-0002",
            source_file="db.log",
            source_locator="line:2",
            timestamp="2026-11-28T10:00:10+00:00",
            service="orders-db",
            severity="CRITICAL",
            event_type="log",
            message="lock wait timeout exceeded",
        ),
    ]
    triage = run_deterministic_triage(events)
    assert triage.incident_type == "database_overload"
    assert triage.severity in {"SEV-1", "SEV-2"}
    assert "orders-db" in triage.affected_services


def test_validate_evidence_references() -> None:
    registry = [
        EvidenceRecord(
            evidence_id="EV-0001",
            source_file="app.log",
            source_locator="line:1",
            event_type="log",
            excerpt="sample",
        )
    ]
    valid, invalid = validate_evidence_references(["EV-0001", "EV-9999"], registry)
    assert valid == ["EV-0001"]
    assert invalid == ["EV-9999"]

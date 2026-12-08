from pathlib import Path

import pytest

from incident_analyst.memory.retrieval import load_knowledge_bundle
from incident_analyst.memory.sqlite_store import EpisodicMemoryStore

PROJECT_ROOT = Path(__file__).resolve().parents[1]


def test_episodic_memory_requires_confirmation_and_persists(tmp_path: Path) -> None:
    db_path = tmp_path / "memory.db"
    store = EpisodicMemoryStore(db_path)

    with pytest.raises(PermissionError):
        store.save_incident(
            incident_id="inc-001",
            service="checkout-service",
            incident_type="deployment_regression",
            severity="SEV-1",
            root_cause="Pool size misconfigured",
            error_signatures="PoolExhaustedError",
            postmortem_summary="Summary",
            evidence_ids=["EV-0001"],
            confirmed_by_user=False,
        )

    store.save_incident(
        incident_id="inc-001",
        service="checkout-service",
        incident_type="deployment_regression",
        severity="SEV-1",
        root_cause="Pool size misconfigured in v2.14.0",
        error_signatures="PoolExhaustedError",
        postmortem_summary="Summary",
        evidence_ids=["EV-0001"],
        confirmed_by_user=True,
    )

    reopened = EpisodicMemoryStore(db_path)
    listed = reopened.list_incidents()
    assert len(listed) == 1
    matches = reopened.search_incidents("PoolExhaustedError")
    assert len(matches) == 1
    assert matches[0]["incident_id"] == "inc-001"


def test_knowledge_bundle_loads_semantic_files() -> None:
    bundle = load_knowledge_bundle(PROJECT_ROOT)
    assert "SOUL.md" in bundle
    assert "EVIDENCE_POLICY.md" in bundle
    assert "POSTMORTEM_STANDARD.md" in bundle

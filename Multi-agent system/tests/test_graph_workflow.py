from pathlib import Path
from unittest.mock import patch

import pytest

from incident_analyst.config import Settings
from incident_analyst.graph import execute_incident_workflow
from incident_analyst.models.router import ModelRouter
from incident_analyst.schemas import ModelUsageRecord

PROJECT_ROOT = Path(__file__).resolve().parents[1]


def test_cross_family_validation_rejects_same_family(tmp_path: Path) -> None:
    settings = Settings(
        project_root=PROJECT_ROOT,
        model_investigation="qwen3:0.6b",
        model_verification="qwen3:1.7b",
    )
    with pytest.raises(ValueError, match="different model family"):
        ModelRouter(settings)


def test_workflow_bounded_retry_on_revise(tmp_path: Path) -> None:
    settings = Settings(
        project_root=PROJECT_ROOT,
        reports_dir=tmp_path / "reports",
        memory_db_path=tmp_path / "memory.db",
        checkpoint_db_path=tmp_path / "checkpoints.db",
        observability_dir=tmp_path / "obs",
    )
    sample = PROJECT_ROOT / "data" / "samples" / "incident-001"
    inv_calls = {"count": 0}

    def scripted_invoke(self, *, role: str, model_name: str, payload: dict):
        if role == "investigator":
            inv_calls["count"] += 1
            cited = ["EV-9999"] if inv_calls["count"] == 1 else ["EV-0001"]
            return (
                {
                    "summary": "Test investigation",
                    "timeline": [],
                    "hypotheses": [
                        {
                            "hypothesis_id": "H-1",
                            "statement": "Pool exhausted after deploy [EV-0001]",
                            "certainty": "likely",
                            "supporting_evidence_ids": cited,
                            "contradicting_evidence_ids": [],
                        }
                    ],
                    "supporting_evidence_ids": cited,
                    "contradicting_evidence_ids": [],
                    "contributing_factors": [],
                    "unresolved_questions": ["Impact unknown"],
                    "confidence": "medium",
                    "confidence_explanation": "Test",
                },
                ModelUsageRecord(
                    role=role,
                    model_name=model_name,
                    model_family="qwen",
                    is_mock=True,
                    latency_ms=1.0,
                ),
            )
        if role == "verifier":
            return (
                {
                    "status": "PASS",
                    "unsupported_claims": [],
                    "invalid_evidence_ids": [],
                    "timeline_issues": [],
                    "contradictions": [],
                    "missing_evidence": [],
                    "required_changes": [],
                    "verifier_model": model_name,
                },
                ModelUsageRecord(
                    role=role,
                    model_name=model_name,
                    model_family="granite",
                    is_mock=True,
                    latency_ms=1.0,
                ),
            )

        return orig_invoke(self, role=role, model_name=model_name, payload=payload)

    from incident_analyst.models.router import FakeOfflineBackend

    orig_invoke = FakeOfflineBackend.invoke_role
    with patch("incident_analyst.models.router.FakeOfflineBackend.invoke_role", scripted_invoke):
        outcome = execute_incident_workflow(input_dir=sample, settings=settings, offline_mock=True)

    assert inv_calls["count"] == 2
    assert outcome["verification"].status == "PASS"
    assert outcome["validation"].valid is True


def test_workflow_insufficient_evidence_produces_inconclusive(tmp_path: Path) -> None:
    settings = Settings(
        project_root=PROJECT_ROOT,
        reports_dir=tmp_path / "reports",
        memory_db_path=tmp_path / "memory.db",
        checkpoint_db_path=tmp_path / "checkpoints.db",
        observability_dir=tmp_path / "obs",
    )
    sparse_case = PROJECT_ROOT / "data" / "eval" / "cases" / "case-09-insufficient-evidence" / "input"
    outcome = execute_incident_workflow(input_dir=sparse_case, settings=settings, offline_mock=True)
    assert outcome["verification"].status == "INSUFFICIENT_EVIDENCE"
    pm_text = (Path(outcome["output_dir"]) / "postmortem.md").read_text(encoding="utf-8")
    assert "INCONCLUSIVE" in pm_text

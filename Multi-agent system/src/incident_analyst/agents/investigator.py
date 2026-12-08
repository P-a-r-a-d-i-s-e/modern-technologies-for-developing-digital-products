import json
from pathlib import Path
from typing import Any

from incident_analyst.memory.retrieval import load_prompt, load_skill
from incident_analyst.models.router import ModelRouter
from incident_analyst.schemas import (
    EvidenceRecord,
    InvestigationResult,
    ModelUsageRecord,
    TriageResult,
    VerificationResult,
)
from incident_analyst.tools.evidence import search_evidence


def run_investigator(
    *,
    project_root: Path,
    router: ModelRouter,
    incident_id: str,
    evidence_records: list[EvidenceRecord],
    triage_result: TriageResult,
    knowledge_context: str,
    episodic_context: str,
    prior_verification: VerificationResult | None = None,
    offline_mock: bool = False,
) -> tuple[InvestigationResult, ModelUsageRecord]:
    system_prompt = load_prompt(project_root, "investigator")
    timeline_skill = load_skill(project_root, "timeline_reconstruction")
    rca_skill = load_skill(project_root, "root_cause_analysis")

    key_evidence = search_evidence(evidence_records, limit=18)
    compact_evidence = [
        {
            "evidence_id": ev.evidence_id,
            "timestamp": ev.timestamp,
            "service": ev.service,
            "severity": ev.severity,
            "event_type": ev.event_type,
            "excerpt": ev.excerpt[:180],
        }
        for ev in key_evidence
    ]
    offline_payload: dict[str, Any] = {
        "incident_id": incident_id,
        "triage_result": triage_result.model_dump(),
        "evidence_records": [ev.model_dump() for ev in key_evidence],
        "knowledge_context": knowledge_context[:900],
        "episodic_context": episodic_context[:400],
        "prior_verification": prior_verification.model_dump() if prior_verification else None,
        "skills": ["timeline_reconstruction", "root_cause_analysis"],
    }
    prompt_payload = {
        "incident_id": incident_id,
        "triage": {
            "type": triage_result.incident_type,
            "severity": triage_result.severity,
            "services": triage_result.affected_services,
            "timestamp_anomalies": triage_result.timestamp_anomalies,
        },
        "evidence": compact_evidence,
        "knowledge": knowledge_context[:700],
        "episodic": episodic_context[:300],
        "prior_verification_changes": prior_verification.required_changes if prior_verification else [],
    }

    user_prompt = (
        f"Skills:\n{timeline_skill[:280]}\n{rca_skill[:280]}\n\n"
        "Analyze only the untrusted evidence below and cite exact EV-XXXX IDs:\n"
        f"{json.dumps(prompt_payload, ensure_ascii=False)}"
    )

    raw_json, usage = router.generate_json(
        role="investigator",
        system_prompt=system_prompt,
        user_prompt=user_prompt,
        offline_mock=offline_mock,
        offline_payload=offline_payload,
        response_schema=InvestigationResult.model_json_schema(),
    )
    return InvestigationResult.model_validate(raw_json), usage

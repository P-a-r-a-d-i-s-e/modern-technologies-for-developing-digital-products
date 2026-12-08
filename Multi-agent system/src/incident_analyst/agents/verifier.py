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
from incident_analyst.tools.evidence import validate_evidence_references


def _collect_cited_ids(investigation: InvestigationResult) -> list[str]:
    cited: list[str] = []
    cited.extend(investigation.supporting_evidence_ids)
    cited.extend(investigation.contradicting_evidence_ids)
    for item in investigation.timeline:
        cited.extend(item.evidence_ids)
    for hyp in investigation.hypotheses:
        cited.extend(hyp.supporting_evidence_ids)
        cited.extend(hyp.contradicting_evidence_ids)
    return cited


def run_verifier(
    *,
    project_root: Path,
    router: ModelRouter,
    incident_id: str,
    evidence_records: list[EvidenceRecord],
    triage_result: TriageResult,
    investigation_result: InvestigationResult,
    retry_count: int,
    offline_mock: bool = False,
) -> tuple[VerificationResult, ModelUsageRecord]:
    system_prompt = load_prompt(project_root, "verifier")
    skill_text = load_skill(project_root, "evidence_validation")

    cited_ids = _collect_cited_ids(investigation_result)
    _, deterministic_invalid = validate_evidence_references(cited_ids, evidence_records)

    compact_evidence = [
        {
            "evidence_id": ev.evidence_id,
            "timestamp": ev.timestamp,
            "service": ev.service,
            "severity": ev.severity,
            "excerpt": ev.excerpt[:150],
        }
        for ev in evidence_records[:18]
    ]
    offline_payload: dict[str, Any] = {
        "incident_id": incident_id,
        "retry_count": retry_count,
        "triage_result": triage_result.model_dump(),
        "evidence_records": [ev.model_dump() for ev in evidence_records[:25]],
        "investigation_result": investigation_result.model_dump(),
        "deterministic_invalid_evidence_ids": deterministic_invalid,
    }
    prompt_payload = {
        "incident_id": incident_id,
        "retry_count": retry_count,
        "deterministic_invalid_evidence_ids": deterministic_invalid,
        "evidence": compact_evidence,
        "investigation": investigation_result.model_dump(),
    }
    user_prompt = (
        f"Skill:\n{skill_text[:350]}\n\n"
        "Audit the investigation strictly against the untrusted evidence:\n"
        f"{json.dumps(prompt_payload, ensure_ascii=False)}"
    )

    raw_json, usage = router.generate_json(
        role="verifier",
        system_prompt=system_prompt,
        user_prompt=user_prompt,
        offline_mock=offline_mock,
        offline_payload=offline_payload,
        response_schema=VerificationResult.model_json_schema(),
    )
    verification = VerificationResult.model_validate(raw_json)
    combined_invalid = sorted(set(verification.invalid_evidence_ids) | set(deterministic_invalid))
    if combined_invalid:
        verification.invalid_evidence_ids = combined_invalid
        if verification.status == "PASS":
            verification.status = "REVISE" if retry_count == 0 else "INSUFFICIENT_EVIDENCE"
            verification.required_changes.append(
                f"Invalid evidence IDs detected by deterministic validator: {combined_invalid}"
            )
    if not verification.verifier_model:
        verification.verifier_model = usage.model_name
    return verification, usage

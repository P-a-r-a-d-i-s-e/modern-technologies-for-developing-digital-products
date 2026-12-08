import json
import re
from pathlib import Path
from typing import Any

from pydantic import BaseModel, Field

from incident_analyst.memory.retrieval import load_prompt, load_skill
from incident_analyst.models.router import ModelRouter
from incident_analyst.schemas import (
    EvidenceRecord,
    InvestigationResult,
    ModelUsageRecord,
    PostmortemResult,
    TriageResult,
    ValidationResult,
    VerificationResult,
)
from incident_analyst.tools.evidence import validate_evidence_references


class PostmortemDraftSchema(BaseModel):
    markdown: str
    cited_evidence_ids: list[str] = Field(default_factory=list)


REQUIRED_SECTIONS = [
    "1. Incident Summary",
    "2. Incident Severity",
    "3. Business and Technical Impact",
    "4. Incident Timeline",
    "5. Detection",
    "6. Root Cause",
    "7. Contributing Factors",
    "8. Resolution",
    "9. Recovery",
    "10. What Went Well",
    "11. What Went Wrong",
    "12. Action Items",
    "13. Unresolved Questions",
    "14. Evidence References",
    "15. Verification Status and Limitations",
]

_EV_TAG_RE = re.compile(r"\bEV-\d{4}\b")


def validate_postmortem_report(
    postmortem: PostmortemResult,
    evidence_records: list[EvidenceRecord],
) -> ValidationResult:
    missing = [sec for sec in REQUIRED_SECTIONS if sec not in postmortem.markdown]
    found_ids = _EV_TAG_RE.findall(postmortem.markdown)
    all_cited = list(dict.fromkeys(postmortem.cited_evidence_ids + found_ids))
    _, invalid = validate_evidence_references(all_cited, evidence_records)

    errors: list[str] = []
    if missing:
        errors.append(f"Missing required sections: {missing}")
    if invalid:
        errors.append(f"Nonexistent evidence IDs referenced: {invalid}")
    if evidence_records and not all_cited:
        errors.append("Postmortem contains zero evidence citations.")

    return ValidationResult(
        valid=not errors,
        missing_sections=missing,
        invalid_evidence_ids=invalid,
        empty_citations=bool(evidence_records and not all_cited),
        errors=errors,
    )


def run_postmortem(
    *,
    project_root: Path,
    router: ModelRouter,
    incident_id: str,
    evidence_records: list[EvidenceRecord],
    triage_result: TriageResult,
    investigation_result: InvestigationResult,
    verification_result: VerificationResult,
    offline_mock: bool = False,
) -> tuple[PostmortemResult, ModelUsageRecord]:
    system_prompt = load_prompt(project_root, "postmortem")
    skill_text = load_skill(project_root, "postmortem_generation")

    compact_evidence = [
        {
            "evidence_id": ev.evidence_id,
            "source": f"{ev.source_file}@{ev.source_locator}",
            "timestamp": ev.timestamp,
            "excerpt": ev.excerpt[:130],
        }
        for ev in evidence_records[:18]
    ]
    offline_payload: dict[str, Any] = {
        "incident_id": incident_id,
        "inconclusive": verification_result.status != "PASS",
        "triage_result": triage_result.model_dump(),
        "investigation_result": investigation_result.model_dump(),
        "verification_result": verification_result.model_dump(),
        "evidence_records": [ev.model_dump() for ev in evidence_records[:25]],
    }
    prompt_payload = {
        "incident_id": incident_id,
        "inconclusive": verification_result.status != "PASS",
        "severity": triage_result.severity,
        "investigation": investigation_result.model_dump(),
        "verification": verification_result.model_dump(),
        "evidence": compact_evidence,
    }
    user_prompt = (
        f"Skill:\n{skill_text[:350]}\n\n"
        "Draft the 15-section postmortem markdown strictly from this verified payload:\n"
        f"{json.dumps(prompt_payload, ensure_ascii=False)}"
    )

    raw_json, usage = router.generate_json(
        role="postmortem",
        system_prompt=system_prompt,
        user_prompt=user_prompt,
        offline_mock=offline_mock,
        offline_payload=offline_payload,
        response_schema=PostmortemDraftSchema.model_json_schema(),
    )
    markdown = str(raw_json.get("markdown", ""))
    cited = [str(eid) for eid in raw_json.get("cited_evidence_ids", [])]
    if not cited:
        cited = list(dict.fromkeys(_EV_TAG_RE.findall(markdown)))

    result = PostmortemResult(
        incident_id=incident_id,
        inconclusive=verification_result.status != "PASS",
        severity=triage_result.severity,
        markdown=markdown,
        cited_evidence_ids=cited,
    )
    return result, usage

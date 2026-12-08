from __future__ import annotations

from pydantic import BaseModel


class EvalCaseSummary(BaseModel):
    case_id: str
    status: str
    root_cause_match: bool | None = None
    severity_match: bool | None = None
    evidence_grounding_rate: float | None = None
    postmortem_valid: bool | None = None
    verification_status: str | None = None
    unsupported_claim_detected: bool | None = None
    retry_count: int = 0
    latency_ms: float | None = None
    total_tokens: int | None = None
    note: str = ""


def compute_eval_aggregates(cases: list[EvalCaseSummary]) -> dict[str, object]:
    completed = [c for c in cases if c.status == "PASS"]
    blocked = [c for c in cases if c.status in {"BLOCKED", "SKIPPED"}]
    failed = [c for c in cases if c.status == "FAIL"]

    def _rate(vals: list[bool | None]) -> float | None:
        valid = [v for v in vals if v is not None]
        if not valid:
            return None
        return round(sum(1 for v in valid if v) / len(valid), 4)

    groundings = [c.evidence_grounding_rate for c in completed if c.evidence_grounding_rate is not None]
    latencies = [c.latency_ms for c in completed if c.latency_ms is not None]

    return {
        "total_cases": len(cases),
        "completed_cases": len(completed),
        "blocked_cases": len(blocked),
        "failed_cases": len(failed),
        "root_cause_accuracy": _rate([c.root_cause_match for c in completed]),
        "severity_accuracy": _rate([c.severity_match for c in completed]),
        "postmortem_completeness_rate": _rate([c.postmortem_valid for c in completed]),
        "avg_evidence_grounding_rate": round(sum(groundings) / len(groundings), 4) if groundings else None,
        "retry_rate": round(sum(1 for c in completed if c.retry_count > 0) / len(completed), 4) if completed else None,
        "avg_latency_ms": round(sum(latencies) / len(latencies), 2) if latencies else None,
    }

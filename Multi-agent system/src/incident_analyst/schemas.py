from __future__ import annotations

from datetime import datetime
from typing import Literal, TypedDict

from pydantic import BaseModel, Field

ConfidenceLevel = Literal["low", "medium", "high"]
CertaintyStatus = Literal["confirmed", "likely", "unknown"]
VerificationStatus = Literal["PASS", "REVISE", "INSUFFICIENT_EVIDENCE"]
SeverityLevel = Literal["SEV-1", "SEV-2", "SEV-3", "SEV-4", "UNKNOWN"]


class InputFileInfo(BaseModel):
    filename: str
    relative_path: str
    extension: str
    size_bytes: int
    sha256: str


class InputManifest(BaseModel):
    incident_id: str
    root_dir: str
    files: list[InputFileInfo] = Field(default_factory=list)
    rejected_files: list[str] = Field(default_factory=list)
    total_size_bytes: int = 0


class NormalizedEvent(BaseModel):
    event_id: str
    source_file: str
    source_locator: str
    timestamp: str | None = None
    raw_timestamp: str | None = None
    timestamp_issue: str | None = None
    service: str | None = None
    severity: str | None = None
    event_type: str = "log"
    message: str
    metadata: dict[str, str] = Field(default_factory=dict)
    redaction_count: int = 0


class EvidenceRecord(BaseModel):
    evidence_id: str
    source_file: str
    source_locator: str
    timestamp: str | None = None
    timestamp_issue: str | None = None
    service: str | None = None
    severity: str | None = None
    event_type: str
    excerpt: str
    metadata: dict[str, str] = Field(default_factory=dict)


class TriageResult(BaseModel):
    incident_type: str
    severity: SeverityLevel
    affected_services: list[str] = Field(default_factory=list)
    matched_rules: list[str] = Field(default_factory=list)
    error_event_count: int = 0
    critical_event_count: int = 0
    deployment_events_detected: bool = False
    timestamp_anomalies: int = 0
    confidence_note: str = ""


class TimelineItem(BaseModel):
    timestamp: str
    description: str
    certainty: CertaintyStatus
    evidence_ids: list[str] = Field(default_factory=list)


class RootCauseHypothesis(BaseModel):
    hypothesis_id: str
    statement: str
    certainty: CertaintyStatus
    supporting_evidence_ids: list[str] = Field(default_factory=list)
    contradicting_evidence_ids: list[str] = Field(default_factory=list)


class InvestigationResult(BaseModel):
    summary: str = ""
    timeline: list[TimelineItem] = Field(default_factory=list)
    hypotheses: list[RootCauseHypothesis] = Field(default_factory=list)
    supporting_evidence_ids: list[str] = Field(default_factory=list)
    contradicting_evidence_ids: list[str] = Field(default_factory=list)
    contributing_factors: list[str] = Field(default_factory=list)
    unresolved_questions: list[str] = Field(default_factory=list)
    confidence: ConfidenceLevel = "low"
    confidence_explanation: str = ""


class VerificationResult(BaseModel):
    status: VerificationStatus
    unsupported_claims: list[str] = Field(default_factory=list)
    invalid_evidence_ids: list[str] = Field(default_factory=list)
    timeline_issues: list[str] = Field(default_factory=list)
    contradictions: list[str] = Field(default_factory=list)
    missing_evidence: list[str] = Field(default_factory=list)
    required_changes: list[str] = Field(default_factory=list)
    verifier_model: str = ""


class PostmortemSection(BaseModel):
    title: str
    content: str


class PostmortemResult(BaseModel):
    incident_id: str
    inconclusive: bool = False
    severity: SeverityLevel = "UNKNOWN"
    markdown: str = ""
    sections: list[PostmortemSection] = Field(default_factory=list)
    cited_evidence_ids: list[str] = Field(default_factory=list)


class ValidationResult(BaseModel):
    valid: bool
    missing_sections: list[str] = Field(default_factory=list)
    invalid_evidence_ids: list[str] = Field(default_factory=list)
    empty_citations: bool = False
    errors: list[str] = Field(default_factory=list)


class ModelUsageRecord(BaseModel):
    role: str
    model_name: str
    model_family: str
    is_mock: bool = False
    prompt_tokens: int | None = None
    eval_tokens: int | None = None
    total_tokens: int | None = None
    latency_ms: float
    load_duration_ms: float | None = None
    prompt_eval_duration_ms: float | None = None
    eval_duration_ms: float | None = None
    retries: int = 0
    error: str | None = None


class ResourceMetrics(BaseModel):
    cpu_percent: float
    ram_used_mb: float
    ram_total_mb: float
    ram_percent: float
    process_rss_mb: float
    disk_free_gb: float
    gpu_status: str = "Not available"
    gpu_utilization_percent: float | None = None
    gpu_memory_used_mb: float | None = None


class TrajectoryStep(BaseModel):
    step_index: int
    node: str
    status: str
    duration_ms: float
    tool_calls: list[str] = Field(default_factory=list)
    summary: str = ""
    timestamp_utc: str = Field(default_factory=lambda: datetime.utcnow().isoformat() + "Z")


class IncidentState(TypedDict, total=False):
    incident_id: str
    run_id: str
    input_dir: str
    output_dir: str
    offline_mock: bool
    trace_id: str
    input_manifest: InputManifest
    normalized_events: list[NormalizedEvent]
    evidence_records: list[EvidenceRecord]
    triage_result: TriageResult
    knowledge_context: str
    episodic_context: str
    investigation_result: InvestigationResult
    verification_result: VerificationResult
    retry_count: int
    postmortem_result: PostmortemResult
    validation_result: ValidationResult
    errors: list[str]
    model_usage: list[ModelUsageRecord]
    resource_metrics: list[ResourceMetrics]
    trajectory: list[TrajectoryStep]

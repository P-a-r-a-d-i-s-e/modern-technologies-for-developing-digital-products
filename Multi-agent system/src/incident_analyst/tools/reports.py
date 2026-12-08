import json
from pathlib import Path
from typing import Any

from incident_analyst.memory.sqlite_store import EpisodicMemoryStore


def write_postmortem(
    output_root: Path,
    incident_id: str,
    postmortem_markdown: str,
    analysis_payload: dict[str, Any],
    evidence_payload: list[dict[str, Any]],
    execution_payload: dict[str, Any],
) -> Path:
    base = output_root.resolve()
    target_dir = (base / incident_id).resolve()
    if not target_dir.is_relative_to(base):
        raise PermissionError(f"Output path escape blocked for incident_id={incident_id}")
    target_dir.mkdir(parents=True, exist_ok=True)

    (target_dir / "postmortem.md").write_text(postmortem_markdown, encoding="utf-8")
    (target_dir / "analysis.json").write_text(
        json.dumps(analysis_payload, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    (target_dir / "evidence.json").write_text(
        json.dumps(evidence_payload, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    (target_dir / "execution.json").write_text(
        json.dumps(execution_payload, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    return target_dir


def save_incident_memory(
    store: EpisodicMemoryStore,
    *,
    incident_id: str,
    service: str,
    incident_type: str,
    severity: str,
    root_cause: str,
    error_signatures: str,
    postmortem_summary: str,
    evidence_ids: list[str],
    confirmed_by_user: bool = False,
) -> None:
    store.save_incident(
        incident_id=incident_id,
        service=service,
        incident_type=incident_type,
        severity=severity,
        root_cause=root_cause,
        error_signatures=error_signatures,
        postmortem_summary=postmortem_summary,
        evidence_ids=evidence_ids,
        confirmed_by_user=confirmed_by_user,
    )

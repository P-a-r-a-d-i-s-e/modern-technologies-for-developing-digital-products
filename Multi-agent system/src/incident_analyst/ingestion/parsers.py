import csv
import json
import re
from datetime import datetime
from pathlib import Path
from typing import Any

_TS_PREFIX_RE = re.compile(r"^(\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}:\d{2}(?:\.\d+)?(?:Z|[+-]\d{2}:\d{2})?)\s+(.*)$")
_BAD_TS_BEFORE_LEVEL_RE = re.compile(r"^(\S+)\s+((?:CRITICAL|FATAL|ERROR|WARN|WARNING|INFO|DEBUG)\b.*)$")
_KV_RE = re.compile(r"\b(service|severity|level|status|host|component)=([A-Za-z0-9_.-]+)")
_LEVEL_RE = re.compile(r"\b(CRITICAL|FATAL|ERROR|WARN|WARNING|INFO|DEBUG)\b")


def parse_timestamp_strict(raw_ts: str | None) -> tuple[str | None, str | None, str | None]:
    if raw_ts is None:
        return None, None, "missing_timestamp"
    cleaned = str(raw_ts).strip()
    if not cleaned:
        return None, None, "empty_timestamp"
    normalized = cleaned.replace("Z", "+00:00")
    try:
        dt = datetime.fromisoformat(normalized)
        return dt.isoformat(), cleaned, None
    except ValueError:
        return None, cleaned, f"unparseable_timestamp: {cleaned}"


def _extract_kv_and_level(text: str) -> tuple[str | None, str | None, dict[str, str]]:
    metadata: dict[str, str] = {}
    for key, val in _KV_RE.findall(text):
        metadata[key] = val
    service = metadata.get("service") or metadata.get("component")
    severity = metadata.get("severity") or metadata.get("level")
    if not severity:
        match = _LEVEL_RE.search(text)
        if match:
            severity = match.group(1)
    if severity == "WARNING":
        severity = "WARN"
    return service, severity, metadata


def _parse_log_or_txt(path: Path, rel_path: str) -> tuple[list[dict[str, Any]], list[str]]:
    records: list[dict[str, Any]] = []
    errors: list[str] = []
    try:
        lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError as exc:
        return [], [f"{rel_path}: read failed: {exc}"]

    for idx, line in enumerate(lines, start=1):
        stripped = line.strip()
        if not stripped:
            continue
        ts_match = _TS_PREFIX_RE.match(stripped)
        bad_ts_match = _BAD_TS_BEFORE_LEVEL_RE.match(stripped)
        if ts_match:
            raw_ts, body = ts_match.group(1), ts_match.group(2)
            ts, raw_kept, ts_issue = parse_timestamp_strict(raw_ts)
        elif bad_ts_match:
            raw_ts, body = bad_ts_match.group(1), bad_ts_match.group(2)
            ts, raw_kept, ts_issue = parse_timestamp_strict(raw_ts)
        else:
            body = stripped
            ts, raw_kept, ts_issue = parse_timestamp_strict(None)
        service, severity, metadata = _extract_kv_and_level(body)
        event_type = "alert" if "alert" in rel_path.lower() else "log"
        records.append(
            {
                "source_file": rel_path,
                "source_locator": f"line:{idx}",
                "timestamp": ts,
                "raw_timestamp": raw_kept,
                "timestamp_issue": ts_issue,
                "service": service,
                "severity": severity,
                "event_type": event_type,
                "message": body,
                "metadata": metadata,
            }
        )
    return records, errors


def _parse_json_file(path: Path, rel_path: str) -> tuple[list[dict[str, Any]], list[str]]:
    try:
        payload = json.loads(path.read_text(encoding="utf-8", errors="replace"))
    except (OSError, json.JSONDecodeError) as exc:
        return [], [f"{rel_path}: invalid JSON: {exc}"]

    items: list[tuple[str, dict[str, Any]]] = []
    if isinstance(payload, list):
        for idx, item in enumerate(payload):
            if isinstance(item, dict):
                items.append((f"$[{idx}]", item))
            else:
                items.append((f"$[{idx}]", {"message": str(item)}))
    elif isinstance(payload, dict):
        if isinstance(payload.get("alerts"), list):
            for idx, item in enumerate(payload["alerts"]):
                if isinstance(item, dict):
                    items.append((f"$.alerts[{idx}]", item))
        elif isinstance(payload.get("events"), list):
            for idx, item in enumerate(payload["events"]):
                if isinstance(item, dict):
                    items.append((f"$.events[{idx}]", item))
        else:
            items.append(("$", payload))
    else:
        return [], [f"{rel_path}: unsupported JSON root type"]

    records: list[dict[str, Any]] = []
    for locator, obj in items:
        raw_ts = obj.get("timestamp") or obj.get("time") or obj.get("startsAt") or obj.get("created_at")
        ts, raw_kept, ts_issue = parse_timestamp_strict(str(raw_ts) if raw_ts is not None else None)
        service = obj.get("service") or obj.get("component")
        severity = obj.get("severity") or obj.get("level") or obj.get("status")
        message = (
            obj.get("message") or obj.get("summary") or obj.get("description") or json.dumps(obj, ensure_ascii=False)
        )
        metadata = {
            str(k): str(v)
            for k, v in obj.items()
            if k not in {"timestamp", "time", "startsAt", "created_at", "message", "summary", "description"}
            and isinstance(v, (str, int, float, bool))
        }
        records.append(
            {
                "source_file": rel_path,
                "source_locator": locator,
                "timestamp": ts,
                "raw_timestamp": raw_kept,
                "timestamp_issue": ts_issue,
                "service": str(service) if service is not None else None,
                "severity": str(severity).upper() if severity is not None else None,
                "event_type": "alert" if "alert" in rel_path.lower() or "alertname" in obj else "json_event",
                "message": str(message),
                "metadata": metadata,
            }
        )
    return records, []


def _parse_csv_file(path: Path, rel_path: str) -> tuple[list[dict[str, Any]], list[str]]:
    records: list[dict[str, Any]] = []
    try:
        with path.open("r", encoding="utf-8", errors="replace", newline="") as handle:
            reader = csv.DictReader(handle)
            if reader.fieldnames is None:
                return [], [f"{rel_path}: empty or malformed CSV header"]
            for idx, row in enumerate(reader, start=1):
                if None in row:
                    return records, [f"{rel_path}: malformed CSV row {idx}"]
                raw_ts = row.get("timestamp") or row.get("deployed_at") or row.get("time")
                ts, raw_kept, ts_issue = parse_timestamp_strict(raw_ts)
                service = row.get("service") or row.get("component")
                severity = row.get("severity") or row.get("status")
                msg_parts = [f"{k}={v}" for k, v in row.items() if v is not None and v != ""]
                event_type = "deployment" if "deploy" in rel_path.lower() or "version" in row else "csv_record"
                records.append(
                    {
                        "source_file": rel_path,
                        "source_locator": f"row:{idx}",
                        "timestamp": ts,
                        "raw_timestamp": raw_kept,
                        "timestamp_issue": ts_issue,
                        "service": service,
                        "severity": severity.upper() if severity else None,
                        "event_type": event_type,
                        "message": "; ".join(msg_parts),
                        "metadata": {k: str(v) for k, v in row.items() if v is not None},
                    }
                )
    except (OSError, csv.Error) as exc:
        return [], [f"{rel_path}: CSV parse failed: {exc}"]
    return records, []


def _parse_markdown_file(path: Path, rel_path: str) -> tuple[list[dict[str, Any]], list[str]]:
    try:
        text = path.read_text(encoding="utf-8", errors="replace").strip()
    except OSError as exc:
        return [], [f"{rel_path}: read failed: {exc}"]
    if not text:
        return [], []
    return [
        {
            "source_file": rel_path,
            "source_locator": "document:1",
            "timestamp": None,
            "raw_timestamp": None,
            "timestamp_issue": "context_document_no_timestamp",
            "service": None,
            "severity": None,
            "event_type": "service_context",
            "message": text[:2000],
            "metadata": {"format": "markdown"},
        }
    ], []


def parse_incident_file(root_dir: Path, rel_path: str) -> tuple[list[dict[str, Any]], list[str]]:
    target = (root_dir / rel_path).resolve()
    if not target.is_relative_to(root_dir.resolve()):
        return [], [f"{rel_path}: path traversal blocked"]
    ext = target.suffix.lower()
    if ext in {".log", ".txt"}:
        return _parse_log_or_txt(target, rel_path)
    if ext == ".json":
        return _parse_json_file(target, rel_path)
    if ext == ".csv":
        return _parse_csv_file(target, rel_path)
    if ext == ".md":
        return _parse_markdown_file(target, rel_path)
    return [], [f"{rel_path}: unsupported extension {ext}"]

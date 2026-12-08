from __future__ import annotations

import json
import logging
from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path
from typing import Any

from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import ReadableSpan, TracerProvider
from opentelemetry.sdk.trace.export import SimpleSpanProcessor, SpanExporter, SpanExportResult


class JsonlSpanExporter(SpanExporter):
    def __init__(self, jsonl_path: Path) -> None:
        self.jsonl_path = jsonl_path
        self.jsonl_path.parent.mkdir(parents=True, exist_ok=True)

    def export(self, spans: Sequence[ReadableSpan]) -> SpanExportResult:
        try:
            with self.jsonl_path.open("a", encoding="utf-8") as handle:
                for span in spans:
                    ctx = span.get_span_context()
                    start_ns = span.start_time or 0
                    end_ns = span.end_time or start_ns
                    record = {
                        "trace_id": format(ctx.trace_id, "032x"),
                        "span_id": format(ctx.span_id, "016x"),
                        "parent_span_id": (format(span.parent.span_id, "016x") if span.parent else None),
                        "name": span.name,
                        "start_ns": start_ns,
                        "end_ns": end_ns,
                        "duration_ms": round((end_ns - start_ns) / 1e6, 3),
                        "attributes": dict(span.attributes) if span.attributes else {},
                        "status": span.status.status_code.name,
                    }
                    handle.write(json.dumps(record, ensure_ascii=False) + "\n")
            return SpanExportResult.SUCCESS
        except Exception:
            return SpanExportResult.FAILURE

    def shutdown(self) -> None:
        return None


def configure_jsonl_logger(log_path: Path) -> logging.Logger:
    log_path.parent.mkdir(parents=True, exist_ok=True)
    logger = logging.getLogger("incident_analyst")
    logger.setLevel(logging.INFO)
    logger.propagate = False
    for handler in list(logger.handlers):
        logger.removeHandler(handler)

    file_handler = logging.FileHandler(log_path, encoding="utf-8")
    logger.addHandler(file_handler)
    return logger


def log_structured_event(
    logger: logging.Logger,
    *,
    event: str,
    run_id: str,
    trace_id: str,
    level: str = "INFO",
    details: dict[str, Any] | None = None,
) -> None:
    payload = {
        "timestamp_utc": datetime.utcnow().isoformat() + "Z",
        "level": level,
        "event": event,
        "run_id": run_id,
        "trace_id": trace_id,
        "details": details or {},
    }
    logger.info(json.dumps(payload, ensure_ascii=False))


class LocalTracingContext:
    def __init__(self, observability_dir: Path) -> None:
        self.observability_dir = observability_dir
        self.spans_path = observability_dir / "spans.jsonl"
        self.logs_path = observability_dir / "events.jsonl"
        self.alerts_path = observability_dir / "alerts.jsonl"

        self.provider = TracerProvider(resource=Resource.create({"service.name": "incident-analyst"}))
        self.exporter = JsonlSpanExporter(self.spans_path)
        self.provider.add_span_processor(SimpleSpanProcessor(self.exporter))
        self.tracer = self.provider.get_tracer("incident_analyst.workflow")
        self.logger = configure_jsonl_logger(self.logs_path)

    @contextmanager
    def span(self, name: str, attributes: dict[str, Any] | None = None) -> Iterator[Any]:
        with self.tracer.start_as_current_span(name, attributes=attributes or {}) as current:
            yield current

    def emit_alert(
        self,
        *,
        code: str,
        message: str,
        run_id: str,
        trace_id: str,
        severity: str = "WARNING",
    ) -> dict[str, Any]:
        self.alerts_path.parent.mkdir(parents=True, exist_ok=True)
        record = {
            "timestamp_utc": datetime.utcnow().isoformat() + "Z",
            "severity": severity,
            "code": code,
            "message": message,
            "run_id": run_id,
            "trace_id": trace_id,
        }
        with self.alerts_path.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(record, ensure_ascii=False) + "\n")
        return record

    def shutdown(self) -> None:
        self.provider.shutdown()

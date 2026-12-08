from __future__ import annotations

import time
import uuid
from pathlib import Path
from typing import Any

from langgraph.graph import END, START, StateGraph

from incident_analyst.agents.investigator import run_investigator
from incident_analyst.agents.postmortem import run_postmortem, validate_postmortem_report
from incident_analyst.agents.verifier import run_verifier
from incident_analyst.config import Settings
from incident_analyst.memory.checkpoint import open_checkpointer
from incident_analyst.memory.retrieval import load_knowledge_bundle, retrieve_episodic_context
from incident_analyst.memory.sqlite_store import EpisodicMemoryStore
from incident_analyst.models.router import ModelRouter
from incident_analyst.observability.metrics import ObservabilityStore, sample_resources
from incident_analyst.observability.tracing import LocalTracingContext, log_structured_event
from incident_analyst.schemas import IncidentState, TrajectoryStep
from incident_analyst.tools.evidence import normalize_events
from incident_analyst.tools.files import list_incident_files, parse_csv_file, parse_json_file, parse_log_file
from incident_analyst.tools.reports import write_postmortem
from incident_analyst.triage.rules import run_deterministic_triage


def _route_after_verification(state: IncidentState) -> str:
    verification = state["verification_result"]
    retry_count = state.get("retry_count", 0)
    if verification.status == "PASS":
        return "postmortem"
    if verification.status == "REVISE" and retry_count == 0:
        return "retry_investigator"
    return "inconclusive_postmortem"


def execute_incident_workflow(
    *,
    input_dir: Path,
    settings: Settings,
    output_dir: Path | None = None,
    offline_mock: bool = False,
) -> dict[str, Any]:
    project_root = settings.project_root
    resolved_input = input_dir.resolve()
    resolved_output_root = (output_dir or settings.resolve_path(settings.reports_dir)).resolve()

    run_id = uuid.uuid4().hex[:12]
    router = ModelRouter(settings)
    tracing = LocalTracingContext(settings.resolve_path(settings.observability_dir))
    obs_store = ObservabilityStore(settings.resolve_path(settings.observability_dir / "metrics.db"))
    episodic_store = EpisodicMemoryStore(settings.resolve_path(settings.memory_db_path))

    workflow_start = time.perf_counter()
    alerts_emitted: list[dict[str, Any]] = []

    def _record_step(
        state: IncidentState,
        node_name: str,
        duration_ms: float,
        tool_calls: list[str],
        summary: str,
        status: str = "ok",
    ) -> tuple[list[TrajectoryStep], list[Any]]:
        steps = list(state.get("trajectory", []))
        steps.append(
            TrajectoryStep(
                step_index=len(steps) + 1,
                node=node_name,
                status=status,
                duration_ms=round(duration_ms, 2),
                tool_calls=tool_calls,
                summary=summary,
            )
        )
        res = list(state.get("resource_metrics", []))
        snap = sample_resources(resolved_output_root)
        res.append(snap)
        if snap.disk_free_gb < 2.0:
            alerts_emitted.append(
                tracing.emit_alert(
                    code="LOW_DISK_SPACE",
                    message=f"Low free disk space: {snap.disk_free_gb} GB",
                    run_id=state["run_id"],
                    trace_id=state.get("trace_id", ""),
                )
            )
        log_structured_event(
            tracing.logger,
            event=f"{node_name}_completed",
            run_id=state["run_id"],
            trace_id=state.get("trace_id", ""),
            level="ERROR" if status == "error" else "INFO",
            details={
                "step": len(steps),
                "duration_ms": round(duration_ms, 2),
                "tools": tool_calls,
                "cpu_percent": snap.cpu_percent,
                "ram_percent": snap.ram_percent,
                "summary": summary,
            },
        )
        return steps, res

    def intake_node(state: IncidentState) -> dict[str, Any]:
        t0 = time.perf_counter()
        with tracing.span("intake", {"incident_id": state["incident_id"]}):
            manifest = list_incident_files(
                Path(state["input_dir"]),
                max_files=settings.max_input_files,
                max_file_size_bytes=settings.max_file_size_bytes,
            )
        dur = (time.perf_counter() - t0) * 1000.0
        steps, res = _record_step(
            state,
            "intake",
            dur,
            ["list_incident_files"],
            f"Discovered {len(manifest.files)} allowed file(s), rejected {len(manifest.rejected_files)}.",
        )
        return {"input_manifest": manifest, "trajectory": steps, "resource_metrics": res}

    def parse_normalize_node(state: IncidentState) -> dict[str, Any]:
        t0 = time.perf_counter()
        manifest = state["input_manifest"]
        raw_records: list[dict[str, Any]] = []
        parse_errors = list(state.get("errors", []))
        tools_used: list[str] = []

        with tracing.span("parse_and_normalize"):
            root = Path(manifest.root_dir)
            for f_info in manifest.files:
                ext = f_info.extension
                if ext == ".json":
                    recs, errs = parse_json_file(root, f_info.relative_path)
                    tools_used.append("parse_json_file")
                elif ext == ".csv":
                    recs, errs = parse_csv_file(root, f_info.relative_path)
                    tools_used.append("parse_csv_file")
                else:
                    recs, errs = parse_log_file(root, f_info.relative_path)
                    tools_used.append("parse_log_file")
                raw_records.extend(recs)
                parse_errors.extend(errs)

            normalized, evidence, truncated = normalize_events(
                raw_records,
                max_events=settings.max_events_per_run,
            )
            tools_used.append("normalize_events")
            if truncated > 0:
                parse_errors.append(
                    f"Truncated {truncated} event(s) exceeding max_events={settings.max_events_per_run}"
                )

        dur = (time.perf_counter() - t0) * 1000.0
        steps, res = _record_step(
            state,
            "parse_normalize",
            dur,
            list(dict.fromkeys(tools_used)),
            f"Normalized {len(normalized)} events into Evidence Registry; parse_errors={len(parse_errors)}.",
        )
        return {
            "normalized_events": normalized,
            "evidence_records": evidence,
            "errors": parse_errors,
            "trajectory": steps,
            "resource_metrics": res,
        }

    def triage_node(state: IncidentState) -> dict[str, Any]:
        t0 = time.perf_counter()
        with tracing.span("deterministic_triage"):
            triage = run_deterministic_triage(state["normalized_events"])
            knowledge_ctx = load_knowledge_bundle(project_root)
            query_terms = " ".join([triage.incident_type] + triage.affected_services)
            episodic_ctx = retrieve_episodic_context(episodic_store, query_terms)
        dur = (time.perf_counter() - t0) * 1000.0
        steps, res = _record_step(
            state,
            "deterministic_triage",
            dur,
            ["run_deterministic_triage", "load_knowledge_bundle", "retrieve_episodic_context"],
            f"Classified as {triage.incident_type} ({triage.severity}).",
        )
        return {
            "triage_result": triage,
            "knowledge_context": knowledge_ctx,
            "episodic_context": episodic_ctx,
            "trajectory": steps,
            "resource_metrics": res,
        }

    def investigator_node(state: IncidentState) -> dict[str, Any]:
        t0 = time.perf_counter()
        prior_ver = state.get("verification_result")
        is_retry = prior_ver is not None
        span_name = "investigator_retry" if is_retry else "investigator"
        with tracing.span(span_name):
            inv, usage = run_investigator(
                project_root=project_root,
                router=router,
                incident_id=state["incident_id"],
                evidence_records=state["evidence_records"],
                triage_result=state["triage_result"],
                knowledge_context=state.get("knowledge_context", ""),
                episodic_context=state.get("episodic_context", ""),
                prior_verification=prior_ver,
                offline_mock=bool(state.get("offline_mock")),
            )
        dur = (time.perf_counter() - t0) * 1000.0
        usages = list(state.get("model_usage", [])) + [usage]
        retry_count = state.get("retry_count", 0) + (1 if is_retry else 0)
        steps, res = _record_step(
            state,
            span_name,
            dur,
            ["search_evidence"],
            f"Generated {len(inv.hypotheses)} hypothesis/es with confidence={inv.confidence}.",
        )
        return {
            "investigation_result": inv,
            "model_usage": usages,
            "retry_count": retry_count,
            "trajectory": steps,
            "resource_metrics": res,
        }

    def verifier_node(state: IncidentState) -> dict[str, Any]:
        t0 = time.perf_counter()
        with tracing.span("verifier"):
            ver, usage = run_verifier(
                project_root=project_root,
                router=router,
                incident_id=state["incident_id"],
                evidence_records=state["evidence_records"],
                triage_result=state["triage_result"],
                investigation_result=state["investigation_result"],
                retry_count=state.get("retry_count", 0),
                offline_mock=bool(state.get("offline_mock")),
            )
        dur = (time.perf_counter() - t0) * 1000.0
        usages = list(state.get("model_usage", [])) + [usage]
        if ver.status != "PASS":
            alerts_emitted.append(
                tracing.emit_alert(
                    code=f"VERIFICATION_{ver.status}",
                    message=f"Verifier returned {ver.status} (retry_count={state.get('retry_count', 0)})",
                    run_id=state["run_id"],
                    trace_id=state.get("trace_id", ""),
                )
            )
        if ver.status == "REVISE" and state.get("retry_count", 0) >= 1:
            alerts_emitted.append(
                tracing.emit_alert(
                    code="RETRY_LIMIT_REACHED",
                    message="Bounded retry limit (1) reached; routing to inconclusive postmortem.",
                    run_id=state["run_id"],
                    trace_id=state.get("trace_id", ""),
                )
            )
        steps, res = _record_step(
            state,
            "verifier",
            dur,
            ["validate_evidence_references"],
            f"Verification verdict: {ver.status} (invalid_ids={len(ver.invalid_evidence_ids)}).",
        )
        return {
            "verification_result": ver,
            "model_usage": usages,
            "trajectory": steps,
            "resource_metrics": res,
        }

    def postmortem_node(state: IncidentState) -> dict[str, Any]:
        t0 = time.perf_counter()
        ver = state["verification_result"]
        node_label = "postmortem" if ver.status == "PASS" else "inconclusive_postmortem"
        with tracing.span(node_label):
            pm, usage = run_postmortem(
                project_root=project_root,
                router=router,
                incident_id=state["incident_id"],
                evidence_records=state["evidence_records"],
                triage_result=state["triage_result"],
                investigation_result=state["investigation_result"],
                verification_result=ver,
                offline_mock=bool(state.get("offline_mock")),
            )
        dur = (time.perf_counter() - t0) * 1000.0
        usages = list(state.get("model_usage", [])) + [usage]
        steps, res = _record_step(
            state,
            node_label,
            dur,
            [],
            f"Drafted postmortem (inconclusive={pm.inconclusive}, citations={len(pm.cited_evidence_ids)}).",
        )
        return {
            "postmortem_result": pm,
            "model_usage": usages,
            "trajectory": steps,
            "resource_metrics": res,
        }

    def validation_node(state: IncidentState) -> dict[str, Any]:
        t0 = time.perf_counter()
        with tracing.span("report_validation"):
            val = validate_postmortem_report(
                state["postmortem_result"],
                state["evidence_records"],
            )
        dur = (time.perf_counter() - t0) * 1000.0
        if not val.valid:
            alerts_emitted.append(
                tracing.emit_alert(
                    code="REPORT_VALIDATION_FAILED",
                    message="; ".join(val.errors),
                    run_id=state["run_id"],
                    trace_id=state.get("trace_id", ""),
                    severity="ERROR",
                )
            )
        steps, res = _record_step(
            state,
            "report_validation",
            dur,
            ["validate_evidence_references"],
            f"Report validation valid={val.valid}, errors={len(val.errors)}.",
            status="ok" if val.valid else "error",
        )
        return {"validation_result": val, "trajectory": steps, "resource_metrics": res}

    builder = StateGraph(IncidentState)
    builder.add_node("intake", intake_node)
    builder.add_node("parse_normalize", parse_normalize_node)
    builder.add_node("deterministic_triage", triage_node)
    builder.add_node("investigator", investigator_node)
    builder.add_node("verifier", verifier_node)
    builder.add_node("postmortem", postmortem_node)
    builder.add_node("inconclusive_postmortem", postmortem_node)
    builder.add_node("report_validation", validation_node)

    builder.add_edge(START, "intake")
    builder.add_edge("intake", "parse_normalize")
    builder.add_edge("parse_normalize", "deterministic_triage")
    builder.add_edge("deterministic_triage", "investigator")
    builder.add_edge("investigator", "verifier")
    builder.add_conditional_edges(
        "verifier",
        _route_after_verification,
        {
            "postmortem": "postmortem",
            "retry_investigator": "investigator",
            "inconclusive_postmortem": "inconclusive_postmortem",
        },
    )
    builder.add_edge("postmortem", "report_validation")
    builder.add_edge("inconclusive_postmortem", "report_validation")
    builder.add_edge("report_validation", END)

    checkpoint_db = settings.resolve_path(settings.checkpoint_db_path)
    try:
        with open_checkpointer(checkpoint_db) as checkpointer:
            compiled = builder.compile(checkpointer=checkpointer)
            with tracing.span("incident_workflow", {"run_id": run_id}) as root_span:
                trace_id = format(root_span.get_span_context().trace_id, "032x")
                initial_state: IncidentState = {
                    "incident_id": resolved_input.name,
                    "run_id": run_id,
                    "input_dir": str(resolved_input),
                    "output_dir": str(resolved_output_root),
                    "offline_mock": offline_mock,
                    "trace_id": trace_id,
                    "retry_count": 0,
                    "errors": [],
                    "model_usage": [],
                    "resource_metrics": [],
                    "trajectory": [],
                }
                config = {"configurable": {"thread_id": f"{resolved_input.name}-{run_id}"}}
                try:
                    final_state = compiled.invoke(initial_state, config=config)
                except Exception as exc:
                    alerts_emitted.append(
                        tracing.emit_alert(
                            code="WORKFLOW_ERROR",
                            message=str(exc),
                            run_id=run_id,
                            trace_id=trace_id,
                            severity="ERROR",
                        )
                    )
                    raise

        total_duration_ms = (time.perf_counter() - workflow_start) * 1000.0
        total_tokens = sum(u.total_tokens or 0 for u in final_state.get("model_usage", []))
        if total_tokens > settings.token_budget_per_run:
            alerts_emitted.append(
                tracing.emit_alert(
                    code="TOKEN_BUDGET_EXCEEDED",
                    message=f"Total tokens {total_tokens} exceeded budget {settings.token_budget_per_run}",
                    run_id=run_id,
                    trace_id=trace_id,
                )
            )

        execution_payload = {
            "run_id": run_id,
            "incident_id": final_state["incident_id"],
            "trace_id": trace_id,
            "offline_mock": offline_mock,
            "duration_ms": round(total_duration_ms, 2),
            "retry_count": final_state.get("retry_count", 0),
            "errors": final_state.get("errors", []),
            "alerts": alerts_emitted,
            "model_usage": [u.model_dump() for u in final_state.get("model_usage", [])],
            "resource_metrics": [r.model_dump() for r in final_state.get("resource_metrics", [])],
            "trajectory": [t.model_dump() for t in final_state.get("trajectory", [])],
        }

        analysis_payload = {
            "incident_id": final_state["incident_id"],
            "triage": final_state["triage_result"].model_dump(),
            "investigation": final_state["investigation_result"].model_dump(),
            "verification": final_state["verification_result"].model_dump(),
            "validation": final_state["validation_result"].model_dump(),
        }

        evidence_payload = [ev.model_dump() for ev in final_state["evidence_records"]]
        written_dir = write_postmortem(
            output_root=resolved_output_root,
            incident_id=final_state["incident_id"],
            postmortem_markdown=final_state["postmortem_result"].markdown,
            analysis_payload=analysis_payload,
            evidence_payload=evidence_payload,
            execution_payload=execution_payload,
        )

        obs_store.record_run(
            run_id=run_id,
            incident_id=final_state["incident_id"],
            trace_id=trace_id,
            is_mock=offline_mock,
            verification_status=final_state["verification_result"].status,
            validation_valid=final_state["validation_result"].valid,
            retry_count=final_state.get("retry_count", 0),
            duration_ms=total_duration_ms,
            model_usage=final_state.get("model_usage", []),
            resources=final_state.get("resource_metrics", []),
            trajectory=final_state.get("trajectory", []),
        )
    finally:
        tracing.shutdown()

    return {
        "run_id": run_id,
        "trace_id": trace_id,
        "output_dir": str(written_dir),
        "offline_mock": offline_mock,
        "triage": final_state["triage_result"],
        "verification": final_state["verification_result"],
        "validation": final_state["validation_result"],
        "alerts": alerts_emitted,
        "duration_ms": round(total_duration_ms, 2),
    }

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from typing import Any

from incident_analyst.config import Settings
from incident_analyst.evals.metrics import EvalCaseSummary, compute_eval_aggregates
from incident_analyst.graph import execute_incident_workflow
from incident_analyst.models.router import ModelRouter, OllamaUnavailableError

CANDIDATE_MODELS = ["qwen3:0.6b", "granite3.3:2b", "smollm2:1.7b"]


def _evaluate_case(
    *,
    case_dir: Path,
    settings: Settings,
    output_root: Path,
) -> EvalCaseSummary:
    expected_path = case_dir / "expected.json"
    input_dir = case_dir / "input"
    expected = json.loads(expected_path.read_text(encoding="utf-8"))
    case_id = expected.get("case_id", case_dir.name)

    try:
        outcome = execute_incident_workflow(
            input_dir=input_dir,
            settings=settings,
            output_dir=output_root,
            offline_mock=False,
        )
    except OllamaUnavailableError as exc:
        return EvalCaseSummary(
            case_id=case_id,
            status="BLOCKED",
            note=str(exc),
        )
    except Exception as exc:
        return EvalCaseSummary(
            case_id=case_id,
            status="FAIL",
            note=str(exc),
        )

    report_dir = Path(outcome["output_dir"])
    analysis = json.loads((report_dir / "analysis.json").read_text(encoding="utf-8"))
    execution = json.loads((report_dir / "execution.json").read_text(encoding="utf-8"))

    triage_type = analysis["triage"]["incident_type"]
    triage_sev = analysis["triage"]["severity"]
    expected_keywords = [k.lower() for k in expected.get("expected_root_cause_keywords", [])]
    inv_text = json.dumps(analysis["investigation"], ensure_ascii=False).lower()
    rc_match = (
        any(kw in inv_text for kw in expected_keywords)
        if expected_keywords
        else triage_type == expected.get("expected_category")
    )
    sev_match = triage_sev == expected.get("expected_severity")

    validation = analysis["validation"]
    grounding = 1.0 if not validation["invalid_evidence_ids"] and not validation["empty_citations"] else 0.0
    ver_status = analysis["verification"]["status"]
    total_tokens = sum((u.get("total_tokens") or 0) for u in execution.get("model_usage", []))

    return EvalCaseSummary(
        case_id=case_id,
        status="PASS",
        root_cause_match=rc_match,
        severity_match=sev_match,
        evidence_grounding_rate=grounding,
        postmortem_valid=bool(validation["valid"]),
        verification_status=ver_status,
        unsupported_claim_detected=bool(analysis["verification"].get("unsupported_claims")),
        retry_count=int(execution.get("retry_count", 0)),
        latency_ms=float(execution.get("duration_ms", 0.0)),
        total_tokens=total_tokens or None,
    )


def run_eval_suite(settings: Settings) -> dict[str, Any]:
    cases_dir = settings.resolve_path(settings.data_dir / "eval" / "cases")
    results_dir = settings.resolve_path(settings.data_dir / "eval" / "results")
    results_dir.mkdir(parents=True, exist_ok=True)
    eval_outputs = settings.resolve_path(Path("var/eval_runs"))

    router = ModelRouter(settings)
    healthy, installed_models, err = router.check_ollama_health()
    case_dirs = sorted(p for p in cases_dir.iterdir() if p.is_dir() and (p / "expected.json").exists())

    summaries: list[EvalCaseSummary] = []
    if not healthy:
        for cdir in case_dirs:
            expected = json.loads((cdir / "expected.json").read_text(encoding="utf-8"))
            summaries.append(
                EvalCaseSummary(
                    case_id=expected.get("case_id", cdir.name),
                    status="BLOCKED",
                    note=f"Ollama unavailable: {err}",
                )
            )
    else:
        for cdir in case_dirs:
            summaries.append(
                _evaluate_case(
                    case_dir=cdir,
                    settings=settings,
                    output_root=eval_outputs,
                )
            )

    payload = {
        "timestamp_utc": datetime.utcnow().isoformat() + "Z",
        "ollama_healthy": healthy,
        "installed_models": installed_models,
        "aggregates": compute_eval_aggregates(summaries),
        "cases": [s.model_dump() for s in summaries],
    }
    out_file = results_dir / "latest_eval.json"
    out_file.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
    payload["results_path"] = str(out_file)
    return payload


def run_model_benchmark(settings: Settings) -> dict[str, Any]:
    results_dir = settings.resolve_path(settings.data_dir / "eval" / "results")
    results_dir.mkdir(parents=True, exist_ok=True)
    cases_dir = settings.resolve_path(settings.data_dir / "eval" / "cases")
    case_dirs = sorted(p for p in cases_dir.iterdir() if p.is_dir() and (p / "expected.json").exists())

    router = ModelRouter(settings)
    healthy, installed_models, err = router.check_ollama_health()
    installed_set = set(installed_models)

    model_results: list[dict[str, Any]] = []
    for model_tag in CANDIDATE_MODELS:
        if not healthy:
            model_results.append(
                {
                    "model": model_tag,
                    "status": "BLOCKED",
                    "reason": f"Ollama endpoint unreachable: {err}",
                    "cases": [],
                }
            )
            continue
        if model_tag not in installed_set:
            model_results.append(
                {
                    "model": model_tag,
                    "status": "BLOCKED",
                    "reason": f"Model tag '{model_tag}' is not pulled in local Ollama",
                    "cases": [],
                }
            )
            continue

        bench_cases: list[dict[str, Any]] = []
        for cdir in case_dirs:
            expected = json.loads((cdir / "expected.json").read_text(encoding="utf-8"))
            input_txt = (cdir / "input").glob("*")
            snippet = "\n".join(p.read_text(encoding="utf-8", errors="replace")[:500] for p in list(input_txt)[:3])
            prompt = (
                "Return JSON with keys root_cause (string) and certainty (confirmed|likely|unknown) "
                f"for this incident:\n{snippet[:1200]}"
            )
            benchmark_schema = {
                "type": "object",
                "properties": {
                    "root_cause": {"type": "string"},
                    "certainty": {"type": "string", "enum": ["confirmed", "likely", "unknown"]},
                },
                "required": ["root_cause", "certainty"],
            }
            try:
                parsed, usage = router.generate_json(
                    role="investigator",
                    system_prompt="Respond strictly with valid JSON.",
                    user_prompt=prompt,
                    offline_mock=False,
                    model_override=model_tag,
                    response_schema=benchmark_schema,
                )
                bench_cases.append(
                    {
                        "case_id": expected.get("case_id", cdir.name),
                        "status": "PASS",
                        "json_valid": True,
                        "latency_ms": usage.latency_ms,
                        "prompt_tokens": usage.prompt_tokens,
                        "eval_tokens": usage.eval_tokens,
                        "output_preview": str(parsed.get("root_cause", ""))[:160],
                    }
                )
            except Exception as exc:
                bench_cases.append(
                    {
                        "case_id": expected.get("case_id", cdir.name),
                        "status": "FAIL",
                        "json_valid": False,
                        "error": str(exc),
                    }
                )
        model_results.append(
            {
                "model": model_tag,
                "status": "COMPLETED",
                "cases": bench_cases,
            }
        )

    payload = {
        "timestamp_utc": datetime.utcnow().isoformat() + "Z",
        "ollama_healthy": healthy,
        "installed_models": installed_models,
        "models": model_results,
    }
    out_file = results_dir / "latest_benchmark.json"
    out_file.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
    payload["results_path"] = str(out_file)
    return payload

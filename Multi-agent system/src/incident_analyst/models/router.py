from __future__ import annotations

import json
import re
import time
from typing import Any

import httpx

from incident_analyst.config import Settings
from incident_analyst.schemas import ModelUsageRecord


class OllamaUnavailableError(RuntimeError):
    pass


class ModelResponseError(RuntimeError):
    pass


def extract_model_family(model_name: str) -> str:
    base = model_name.split(":")[0].strip().lower()
    if base.startswith("qwen"):
        return "qwen"
    if base.startswith("granite"):
        return "granite"
    if base.startswith("smollm"):
        return "smollm"
    if base.startswith("llama"):
        return "llama"
    if base.startswith("mistral"):
        return "mistral"
    return re.sub(r"[0-9._-]+$", "", base) or base


def extract_json_object(raw_text: str) -> dict[str, Any]:
    text = raw_text.strip()
    if text.startswith("```"):
        lines = text.splitlines()
        if lines and lines[0].startswith("```"):
            lines = lines[1:]
        if lines and lines[-1].strip() == "```":
            lines = lines[:-1]
        text = "\n".join(lines).strip()
    try:
        parsed = json.loads(text)
        if isinstance(parsed, dict):
            return parsed
    except json.JSONDecodeError:
        pass

    start = text.find("{")
    end = text.rfind("}")
    if start != -1 and end > start:
        candidate = text[start : end + 1]
        parsed = json.loads(candidate)
        if isinstance(parsed, dict):
            return parsed
    raise ModelResponseError("Model output did not contain a valid JSON object")


class FakeOfflineBackend:
    def invoke_role(
        self,
        *,
        role: str,
        model_name: str,
        payload: dict[str, Any],
    ) -> tuple[dict[str, Any], ModelUsageRecord]:
        start = time.perf_counter()
        evidence = payload.get("evidence_records", [])
        triage = payload.get("triage_result", {})
        retry_count = int(payload.get("retry_count", 0))
        valid_ids = [ev["evidence_id"] for ev in evidence]

        if role == "investigator":
            error_evs = [
                ev for ev in evidence if (ev.get("severity") or "").upper() in {"ERROR", "CRITICAL", "FATAL", "FIRING"}
            ]
            deploy_evs = [ev for ev in evidence if ev.get("event_type") == "deployment"]
            key_evs = (deploy_evs + error_evs)[:6] or evidence[:4]
            cited = [ev["evidence_id"] for ev in key_evs]

            timeline = [
                {
                    "timestamp": ev.get("timestamp") or "Unknown",
                    "description": f"[{ev.get('service') or 'unknown-service'}] {ev.get('excerpt', '')[:160]}",
                    "certainty": "confirmed" if ev.get("timestamp") else "unknown",
                    "evidence_ids": [ev["evidence_id"]],
                }
                for ev in key_evs
            ]

            if not error_evs and triage.get("incident_type") in {"undetermined", "data_integrity_or_ambiguity"}:
                hypotheses = [
                    {
                        "hypothesis_id": "H-1",
                        "statement": "Insufficient corroborating error telemetry to establish a confirmed root cause.",
                        "certainty": "unknown",
                        "supporting_evidence_ids": cited[:1],
                        "contradicting_evidence_ids": [],
                    }
                ]
                unresolved = [
                    "No confirmed root-cause error chain present in provided logs.",
                    "Additional application and infrastructure telemetry required.",
                ]
                conf = "low"
                expl = "Mock offline analysis: sparse or ambiguous evidence."
            else:
                inc_type = triage.get("incident_type", "undetermined")
                services = ", ".join(triage.get("affected_services", [])) or "target service"
                hypotheses = [
                    {
                        "hypothesis_id": "H-1",
                        "statement": (
                            f"Probable {inc_type.replace('_', ' ')} affecting {services} "
                            "observed across correlated events."
                        ),
                        "certainty": "likely" if cited else "unknown",
                        "supporting_evidence_ids": cited,
                        "contradicting_evidence_ids": [],
                    }
                ]
                unresolved = [
                    "Affected end-user count is not recorded in provided logs.",
                    "Exact post-incident permanent fix verification is not present.",
                ]
                conf = "medium" if cited else "low"
                expl = "OFFLINE MOCK DEMO: grounded strictly to parsed Evidence Registry IDs."

            result: dict[str, Any] = {
                "summary": (
                    f"[OFFLINE MOCK DEMO] Preliminary {triage.get('incident_type', 'incident')} "
                    f"analysis across {len(evidence)} evidence records."
                ),
                "timeline": timeline,
                "hypotheses": hypotheses,
                "supporting_evidence_ids": cited,
                "contradicting_evidence_ids": [],
                "contributing_factors": [
                    f"Deterministic triage rule match: {rule}" for rule in triage.get("matched_rules", [])[:3]
                ],
                "unresolved_questions": unresolved,
                "confidence": conf,
                "confidence_explanation": expl,
            }
        elif role == "verifier":
            inv = payload.get("investigation_result", {})
            cited_all = list(inv.get("supporting_evidence_ids", []))
            for item in inv.get("timeline", []):
                cited_all.extend(item.get("evidence_ids", []))
            invalid_ids = [eid for eid in cited_all if eid not in set(valid_ids)]

            if not valid_ids or (
                triage.get("incident_type") in {"undetermined", "data_integrity_or_ambiguity"}
                and triage.get("error_event_count", 0) == 0
                and triage.get("critical_event_count", 0) == 0
            ):
                status = "INSUFFICIENT_EVIDENCE"
                missing = ["No actionable error or critical alerts in Evidence Registry."]
                req_changes: list[str] = []
            elif invalid_ids and retry_count == 0:
                status = "REVISE"
                missing = []
                req_changes = [f"Remove or replace invalid evidence IDs: {invalid_ids}"]
            else:
                status = "PASS" if not invalid_ids else "INSUFFICIENT_EVIDENCE"
                missing = ["Exact user impact count not present in logs."]
                req_changes = []

            result = {
                "status": status,
                "unsupported_claims": [],
                "invalid_evidence_ids": invalid_ids,
                "timeline_issues": (
                    [f"{triage.get('timestamp_anomalies', 0)} event(s) lack valid ISO-8601 timestamps."]
                    if triage.get("timestamp_anomalies", 0) > 0
                    else []
                ),
                "contradictions": [],
                "missing_evidence": missing,
                "required_changes": req_changes,
                "verifier_model": f"{model_name} (OFFLINE MOCK)",
            }
        else:
            inv = payload.get("investigation_result", {})
            ver = payload.get("verification_result", {})
            inconclusive = ver.get("status") != "PASS"
            cited_ids: list[str] = []
            for eid in inv.get("supporting_evidence_ids", []):
                if eid in valid_ids and eid not in cited_ids:
                    cited_ids.append(eid)
            for item in inv.get("timeline", []):
                for eid in item.get("evidence_ids", []):
                    if eid in valid_ids and eid not in cited_ids:
                        cited_ids.append(eid)

            timeline_lines = (
                "\n".join(
                    f"- **{item.get('timestamp', 'Unknown')}** ({item.get('certainty', 'unknown')}): "
                    f"{item.get('description', '')} [{', '.join(item.get('evidence_ids', []))}]"
                    for item in inv.get("timeline", [])
                )
                or "- Not established [No valid timeline evidence]"
            )

            hyp_lines = (
                "\n".join(
                    f"- **{h.get('hypothesis_id')}** ({h.get('certainty')}): {h.get('statement')} "
                    f"[{', '.join(h.get('supporting_evidence_ids', []))}]"
                    for h in inv.get("hypotheses", [])
                )
                or "- Not established"
            )

            ev_lines = (
                "\n".join(
                    f"- `{ev['evidence_id']}` ({ev['source_file']} @ {ev['source_locator']}): {ev['excerpt'][:160]}"
                    for ev in evidence
                    if ev["evidence_id"] in set(cited_ids)
                )
                or "- Not provided"
            )

            unresolved_lines = "\n".join(f"- {q}" for q in inv.get("unresolved_questions", [])) or "- None recorded"

            status_banner = (
                "INCONCLUSIVE — Verification status: " + str(ver.get("status", "UNKNOWN"))
                if inconclusive
                else "VERIFIED (OFFLINE MOCK DEMO)"
            )
            sev = triage.get("severity", "UNKNOWN")
            services = ", ".join(triage.get("affected_services", [])) or "Unknown"

            md = "\n\n".join(
                [
                    f"# Postmortem: {payload.get('incident_id', 'incident')}",
                    f"## 1. Incident Summary\n{status_banner}. {inv.get('summary', 'Not established.')}",
                    f"## 2. Incident Severity\n{sev} ({triage.get('confidence_note', 'Deterministic triage')})",
                    (
                        f"## 3. Business and Technical Impact\nAffected services: {services}. "
                        "Affected user count: Unknown (not provided in source logs)."
                    ),
                    f"## 4. Incident Timeline\n{timeline_lines}",
                    (
                        "## 5. Detection\nDetected via ingested alert/log telemetry. "
                        f"Primary evidence: {', '.join(cited_ids[:3]) or 'Not provided'}."
                    ),
                    f"## 6. Root Cause\n{hyp_lines}",
                    "## 7. Contributing Factors\n"
                    + ("\n".join(f"- {cf}" for cf in inv.get("contributing_factors", [])) or "- Not established"),
                    "## 8. Resolution\nNot established in provided incident artifacts (manual verification required).",
                    "## 9. Recovery\nUnknown — recovery confirmation telemetry was not provided.",
                    "## 10. What Went Well\n- Incident artifacts were captured and preserved for structured triage.",
                    "## 11. What Went Wrong\n- Service degradation or ambiguity detected; see Timeline and Root Cause.",
                    (
                        "## 12. Action Items\n- Validate root cause hypothesis with live telemetry "
                        "and confirm rollback/mitigation status."
                    ),
                    f"## 13. Unresolved Questions\n{unresolved_lines}",
                    f"## 14. Evidence References\n{ev_lines}",
                    (
                        f"## 15. Verification Status and Limitations\nStatus: {ver.get('status', 'UNKNOWN')}. "
                        "Generated in OFFLINE MOCK DEMO mode without live Ollama inference."
                    ),
                ]
            )
            result = {"markdown": md, "cited_evidence_ids": cited_ids}

        elapsed_ms = (time.perf_counter() - start) * 1000.0
        usage = ModelUsageRecord(
            role=role,
            model_name=f"{model_name} [OFFLINE MOCK]",
            model_family=extract_model_family(model_name),
            is_mock=True,
            prompt_tokens=None,
            eval_tokens=None,
            total_tokens=None,
            latency_ms=round(elapsed_ms, 2),
        )
        return result, usage


class ModelRouter:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self.offline_backend = FakeOfflineBackend()
        self.validate_cross_family()

    def validate_cross_family(self) -> None:
        inv_fam = extract_model_family(self.settings.model_investigation)
        ver_fam = extract_model_family(self.settings.model_verification)
        if inv_fam == ver_fam:
            raise ValueError(
                f"Verification model ({self.settings.model_verification}) must use a different "
                f"model family from investigation model ({self.settings.model_investigation})."
            )

    def model_for_role(self, role: str) -> str:
        mapping = {
            "investigator": self.settings.model_investigation,
            "verifier": self.settings.model_verification,
            "postmortem": self.settings.model_postmortem,
        }
        if role not in mapping:
            raise ValueError(f"Unknown agent role: {role}")
        return mapping[role]

    def check_ollama_health(self) -> tuple[bool, list[str], str | None]:
        url = f"{self.settings.ollama_base_url.rstrip('/')}/api/tags"
        try:
            with httpx.Client(timeout=5.0) as client:
                resp = client.get(url)
                resp.raise_for_status()
                data = resp.json()
                models = [str(m.get("name")) for m in data.get("models", []) if m.get("name")]
                return True, models, None
        except Exception as exc:
            return False, [], str(exc)

    def list_loaded_models(self) -> list[dict[str, Any]]:
        url = f"{self.settings.ollama_base_url.rstrip('/')}/api/ps"
        try:
            with httpx.Client(timeout=5.0) as client:
                resp = client.get(url)
                resp.raise_for_status()
                data = resp.json()
                return list(data.get("models", []))
        except Exception:
            return []

    def generate_json(
        self,
        *,
        role: str,
        system_prompt: str,
        user_prompt: str,
        offline_mock: bool = False,
        offline_payload: dict[str, Any] | None = None,
        model_override: str | None = None,
        response_schema: dict[str, Any] | None = None,
    ) -> tuple[dict[str, Any], ModelUsageRecord]:
        model_name = model_override or self.model_for_role(role)
        if offline_mock:
            return self.offline_backend.invoke_role(
                role=role,
                model_name=model_name,
                payload=offline_payload or {},
            )

        url = f"{self.settings.ollama_base_url.rstrip('/')}/api/chat"
        body: dict[str, Any] = {
            "model": model_name,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            "stream": False,
            "format": response_schema if response_schema is not None else "json",
            "keep_alive": self.settings.model_keep_alive,
            "options": {
                "temperature": self.settings.model_temperature,
                "num_ctx": self.settings.model_context_size,
                "num_predict": self.settings.model_max_output_tokens,
            },
        }
        if extract_model_family(model_name) == "qwen":
            body["think"] = False

        last_err: Exception | None = None
        retries = 0
        for attempt in range(self.settings.model_max_retries + 1):
            start = time.perf_counter()
            try:
                with httpx.Client(timeout=float(self.settings.model_timeout_seconds)) as client:
                    resp = client.post(url, json=body)
                    if resp.status_code == 400 and ("think" in body or isinstance(body.get("format"), dict)):
                        body.pop("think", None)
                        body["format"] = "json"
                        resp = client.post(url, json=body)
                    resp.raise_for_status()
                    raw = resp.json()
                latency_ms = (time.perf_counter() - start) * 1000.0
                content = raw.get("message", {}).get("content", "")
                parsed = extract_json_object(content)

                prompt_toks = raw.get("prompt_eval_count")
                eval_toks = raw.get("eval_count")
                total_toks = (
                    (int(prompt_toks) + int(eval_toks)) if prompt_toks is not None and eval_toks is not None else None
                )
                usage = ModelUsageRecord(
                    role=role,
                    model_name=model_name,
                    model_family=extract_model_family(model_name),
                    is_mock=False,
                    prompt_tokens=int(prompt_toks) if prompt_toks is not None else None,
                    eval_tokens=int(eval_toks) if eval_toks is not None else None,
                    total_tokens=total_toks,
                    latency_ms=round(latency_ms, 2),
                    load_duration_ms=round(raw["load_duration"] / 1e6, 2) if "load_duration" in raw else None,
                    prompt_eval_duration_ms=(
                        round(raw["prompt_eval_duration"] / 1e6, 2) if "prompt_eval_duration" in raw else None
                    ),
                    eval_duration_ms=round(raw["eval_duration"] / 1e6, 2) if "eval_duration" in raw else None,
                    retries=retries,
                )
                return parsed, usage
            except httpx.ConnectError as exc:
                raise OllamaUnavailableError(
                    f"Ollama endpoint unreachable at {self.settings.ollama_base_url}. "
                    "Start Ollama locally or use `incident-analyst demo --offline`."
                ) from exc
            except (httpx.HTTPError, ModelResponseError, json.JSONDecodeError) as exc:
                last_err = exc
                retries += 1
                if attempt >= self.settings.model_max_retries:
                    break

        if isinstance(last_err, (ModelResponseError, json.JSONDecodeError)):
            raise ModelResponseError(
                f"Model '{model_name}' returned invalid JSON after {retries} attempt(s): {last_err}"
            ) from last_err

        raise OllamaUnavailableError(
            f"Ollama call failed for model '{model_name}' after {retries} attempt(s): {last_err}"
        )

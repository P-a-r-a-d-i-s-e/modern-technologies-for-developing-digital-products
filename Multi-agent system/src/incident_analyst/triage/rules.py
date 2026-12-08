from incident_analyst.schemas import NormalizedEvent, SeverityLevel, TriageResult


def run_deterministic_triage(events: list[NormalizedEvent]) -> TriageResult:
    services: set[str] = set()
    matched_rules: list[str] = []
    error_count = 0
    critical_count = 0
    deploy_detected = False
    timestamp_anomalies = 0

    db_hits = 0
    external_hits = 0
    resource_hits = 0
    deploy_fail_hits = 0

    for ev in events:
        if ev.service:
            services.add(ev.service)
        sev = (ev.severity or "").upper()
        if sev in {"ERROR", "ERR"}:
            error_count += 1
        elif sev in {"CRITICAL", "FATAL", "SEV-1", "P1", "FIRING"}:
            critical_count += 1

        if ev.timestamp_issue and ev.event_type != "service_context":
            timestamp_anomalies += 1

        text = ev.message.lower()
        if ev.event_type == "deployment" or "deploy" in text or "release" in text or "rollback" in text:
            deploy_detected = True
            if "fail" in text or "error" in text or "regression" in text or "bad" in text:
                deploy_fail_hits += 1

        if any(
            tok in text
            for tok in ("pool", "deadlock", "lock wait", "too many connections", "slow query", "postgres", "orders-db")
        ):
            db_hits += 1
        if any(
            tok in text
            for tok in ("502", "503", "504", "upstream", "payment-gateway", "circuit breaker", "dns", "tls handshake")
        ):
            external_hits += 1
        if any(
            tok in text
            for tok in ("oom", "out of memory", "oomkilled", "heap", "memory pressure", "disk full", "enospc")
        ):
            resource_hits += 1

    scores = {
        "database_overload": db_hits,
        "external_dependency_failure": external_hits,
        "resource_exhaustion": resource_hits,
        "deployment_regression": deploy_fail_hits
        + (2 if deploy_detected and (error_count + critical_count) > 0 else 0),
    }

    incident_type = "undetermined"
    best_score = 0
    for category, score in scores.items():
        if score > best_score:
            best_score = score
            incident_type = category

    if best_score > 0:
        matched_rules.append(f"rule:category={incident_type}(score={best_score})")
    if deploy_detected:
        matched_rules.append("rule:deployment_event_present")
    if timestamp_anomalies > 0:
        matched_rules.append(f"rule:timestamp_anomalies={timestamp_anomalies}")
        if incident_type == "undetermined":
            incident_type = "data_integrity_or_ambiguity"

    severity: SeverityLevel = "UNKNOWN"
    if critical_count >= 2 or (critical_count >= 1 and error_count >= 3):
        severity = "SEV-1"
        matched_rules.append("rule:severity=SEV-1")
    elif critical_count >= 1 or error_count >= 3:
        severity = "SEV-2"
        matched_rules.append("rule:severity=SEV-2")
    elif error_count >= 1:
        severity = "SEV-3"
        matched_rules.append("rule:severity=SEV-3")
    elif len(events) > 0:
        matched_rules.append("rule:severity=UNKNOWN_LOW_SIGNAL")

    confidence_note = (
        f"Deterministic rules matched {len(matched_rules)} rule(s); "
        f"errors={error_count}, critical={critical_count}, timestamp_anomalies={timestamp_anomalies}."
    )

    return TriageResult(
        incident_type=incident_type,
        severity=severity,
        affected_services=sorted(services),
        matched_rules=matched_rules,
        error_event_count=error_count,
        critical_event_count=critical_count,
        deployment_events_detected=deploy_detected,
        timestamp_anomalies=timestamp_anomalies,
        confidence_note=confidence_note,
    )

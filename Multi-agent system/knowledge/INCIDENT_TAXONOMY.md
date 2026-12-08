# Incident Taxonomy

| Category | Typical Signals | Default Severity Range |
|---|---|---|
| `deployment_regression` | Recent deploy event followed by 5xx/exception spike | SEV-1 to SEV-2 |
| `database_overload` | Pool exhaustion, lock wait timeout, high query latency | SEV-1 to SEV-2 |
| `external_dependency_failure` | Upstream 502/503/504, circuit breaker open, DNS/TLS timeout | SEV-2 to SEV-3 |
| `resource_exhaustion` | OOMKilled, heap pressure, CPU throttling, disk full | SEV-1 to SEV-2 |
| `data_integrity_or_ambiguity` | Missing timestamps, conflicting logs, sparse telemetry | UNKNOWN to SEV-3 |
| `undetermined` | Insufficient error or correlation signals | UNKNOWN |

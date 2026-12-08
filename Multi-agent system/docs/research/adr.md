# Architectural Decision Records (ADR)

## ADR-001: Local Python CLI Without Web/Desktop UI
- **Decision:** Implement Incident Analyst strictly as a Python 3.11 Typer CLI (`incident-analyst`).
- **Context:** Target workstation has 8 GB RAM and Intel Core i3-6100U (2C/4T). Running a web frontend or Electron shell adds memory overhead and complexity outside project scope.
- **Consequences:** Minimal RSS footprint, scriptable PowerShell workflows, easy CI testing.

## ADR-002: Local Ollama Runtime with Sequential Single-Model Residency
- **Decision:** Route inference exclusively to `http://127.0.0.1:11434` via a custom `ModelRouter` with `MODEL_KEEP_ALIVE=0` and sequential requests.
- **Context:** Paid APIs and cloud inference are prohibited. Keeping two models resident simultaneously exceeds comfortable headroom on an 8 GB Windows 10 Pro host.
- **Consequences:** No parallel inference; higher end-to-end latency due to model loading/unloading, traded for stability and zero cost.

## ADR-003: Deterministic Rule-Based Triage Without Auxiliary Classifier Model
- **Decision:** Perform initial incident classification and severity scoring using transparent deterministic Python rules (`src/incident_analyst/triage/rules.py`) instead of an auxiliary ML/LLM classifier.
- **Context:** Target workstation has 8 GB RAM and Intel Core i3-6100U (2C/4T); adding another classifier model increases latency and memory pressure while reducing rule transparency.
- **Consequences:** Sub-100ms triage execution, zero extra RAM footprint, and deterministic, auditable rule matching (`matched_rules`).

## ADR-004: LangGraph Orchestration with Bounded Single Retry
- **Decision:** Use a single `langgraph.graph.StateGraph` with typed `IncidentState`, conditional edges, SQLite checkpointer, and a hard cap of `retry_count <= 1`.
- **Consequences:** Prevents infinite loops on weak small models while guaranteeing deterministic fallback to an `INCONCLUSIVE` postmortem.

## ADR-005: Three-Layer Local Memory Without Vector DB
- **Decision:** Combine Working Memory (LangGraph `SqliteSaver`), Episodic Memory (SQLite + FTS5 with explicit user confirmation), and Knowledge Memory (6 Markdown files).
- **Consequences:** Zero external database daemons; transparent auditability; limited semantic synonym matching compared to embeddings.

## ADR-006: Local OpenTelemetry + SQLite + JSONL Observability
- **Decision:** Use OpenTelemetry SDK with a custom `JsonlSpanExporter`, Python JSONL logging, SQLite metrics DB, `psutil`, optional `nvidia-smi`, and Matplotlib static charts.
- **Consequences:** Zero cloud dependencies (no Langfuse/Phoenix Cloud) and zero background server overhead.

## ADR-007: Restricted Tool Boundaries + Optional Windows Sandbox for Offline Demo
- **Decision:** Enforce read-only input confinement, symlink rejection, secret redaction, no shell/eval tools for agents, and provide a read-only `.wsb` profile for offline demo testing.
- **Consequences:** Path confinement is not equated to an OS-level sandbox; full live LLM inference inside Windows Sandbox is documented as resource-constrained on 8 GB hosts.

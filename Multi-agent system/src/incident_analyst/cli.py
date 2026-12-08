from __future__ import annotations

import importlib
import json
import sqlite3
import sys
from pathlib import Path

import typer

from incident_analyst.config import get_settings
from incident_analyst.evals.runner import CANDIDATE_MODELS, run_eval_suite, run_model_benchmark
from incident_analyst.graph import execute_incident_workflow
from incident_analyst.memory.sqlite_store import EpisodicMemoryStore
from incident_analyst.models.router import ModelRouter, OllamaUnavailableError
from incident_analyst.observability.dashboard import (
    export_observability_html,
    format_observability_dashboard,
    render_observability_charts,
)
from incident_analyst.observability.metrics import ObservabilityStore, sample_resources
from incident_analyst.reporting.pdf import _find_cyrillic_fonts, build_project_pdf

app = typer.Typer(
    name="incident-analyst",
    help="Local multi-agent CLI for IT incident analysis and evidence-grounded postmortems.",
    no_args_is_help=True,
)

models_app = typer.Typer(help="Inspect and benchmark local Ollama models.")
memory_app = typer.Typer(help="Inspect and search confirmed episodic incident memory.")
observability_app = typer.Typer(help="Generate local observability metrics and charts.")
report_app = typer.Typer(help="Build project documentation reports.")

app.add_typer(models_app, name="models")
app.add_typer(memory_app, name="memory")
app.add_typer(observability_app, name="observability")
app.add_typer(report_app, name="report")


@app.command()
def doctor(
    project_root: Path | None = typer.Option(None, "--project-root", help="Project root directory."),
) -> None:
    settings = get_settings(project_root)
    typer.echo(f"Python: {sys.version.split()[0]}")

    required_pkgs = [
        "langgraph",
        "langgraph.checkpoint.sqlite",
        "pydantic",
        "httpx",
        "psutil",
        "matplotlib",
        "reportlab",
        "opentelemetry.sdk.trace",
        "typer",
    ]
    missing_pkgs: list[str] = []
    for pkg in required_pkgs:
        try:
            importlib.import_module(pkg)
            typer.echo(f"  [PASS] dependency: {pkg}")
        except ImportError:
            missing_pkgs.append(pkg)
            typer.echo(f"  [FAIL] dependency missing: {pkg}")

    try:
        conn = sqlite3.connect(":memory:")
        conn.execute("CREATE VIRTUAL TABLE t USING fts5(content)")
        conn.close()
        typer.echo("  [PASS] SQLite + FTS5: available")
    except Exception as exc:
        typer.echo(f"  [FAIL] SQLite FTS5 error: {exc}")

    try:
        reg, _, _ = _find_cyrillic_fonts()
        typer.echo(f"  [PASS] ReportLab Cyrillic font: {reg}")
    except Exception as exc:
        typer.echo(f"  [WARN] ReportLab Cyrillic font: {exc}")

    res = sample_resources(settings.project_root)
    typer.echo(
        f"  [INFO] Host resources: CPU={res.cpu_percent}% RAM={res.ram_used_mb:.0f}/{res.ram_total_mb:.0f} MB "
        f"({res.ram_percent}%) FreeDisk={res.disk_free_gb:.1f} GB"
    )
    typer.echo(f"  [INFO] GPU telemetry: {res.gpu_status}")

    router = ModelRouter(settings)
    healthy, installed, err = router.check_ollama_health()
    if healthy:
        typer.echo(f"  [PASS] Ollama endpoint ({settings.ollama_base_url}): reachable")
        for tag in CANDIDATE_MODELS:
            state = "installed" if tag in installed else "NOT PULLED"
            typer.echo(f"    - {tag}: {state}")
    else:
        typer.echo(f"  [BLOCKED] Ollama endpoint ({settings.ollama_base_url}): unreachable ({err})")
        typer.echo("    Offline demo works via: incident-analyst demo --offline")

    if missing_pkgs:
        raise typer.Exit(code=1)


@models_app.command("list")
def models_list(
    project_root: Path | None = typer.Option(None, "--project-root", help="Project root directory."),
) -> None:
    settings = get_settings(project_root)
    router = ModelRouter(settings)
    typer.echo("Configured role routing:")
    typer.echo(f"  investigator -> {settings.model_investigation}")
    typer.echo(f"  verifier     -> {settings.model_verification}")
    typer.echo(f"  postmortem   -> {settings.model_postmortem}")

    healthy, installed, err = router.check_ollama_health()
    if not healthy:
        typer.echo(f"Ollama unavailable at {settings.ollama_base_url}: {err}")
        raise typer.Exit(code=1)
    typer.echo("Installed Ollama models:")
    if not installed:
        typer.echo("  (none installed)")
    for name in installed:
        typer.echo(f"  - {name}")


@models_app.command("benchmark")
def models_benchmark(
    project_root: Path | None = typer.Option(None, "--project-root", help="Project root directory."),
) -> None:
    settings = get_settings(project_root)
    result = run_model_benchmark(settings)
    typer.echo(f"Benchmark saved to: {result['results_path']}")
    for entry in result["models"]:
        typer.echo(f"  - {entry['model']}: {entry['status']} {entry.get('reason', '')}".strip())
    if not result["ollama_healthy"]:
        raise typer.Exit(code=1)


@app.command()
def demo(
    offline: bool = typer.Option(False, "--offline", help="Run workflow with explicit FakeOfflineBackend (no Ollama)."),
    sample: Path | None = typer.Option(None, "--sample", help="Sample incident directory."),
    project_root: Path | None = typer.Option(None, "--project-root", help="Project root directory."),
) -> None:
    settings = get_settings(project_root)
    if not offline:
        typer.echo("Pass --offline to run the mock workflow demo, or use `analyze` for live Ollama.")
        raise typer.Exit(code=2)

    sample_dir = sample or (settings.resolve_path(settings.data_dir / "samples" / "incident-001"))
    typer.echo("=== OFFLINE MOCK DEMO (no real LLM inference; test doubles active) ===")
    outcome = execute_incident_workflow(
        input_dir=sample_dir,
        settings=settings,
        offline_mock=True,
    )
    typer.echo(f"Run ID: {outcome['run_id']} | Trace ID: {outcome['trace_id']}")
    typer.echo(f"Triage: {outcome['triage'].incident_type} ({outcome['triage'].severity})")
    typer.echo(f"Verification: {outcome['verification'].status}")
    typer.echo(f"Validation valid: {outcome['validation'].valid}")
    typer.echo(f"Artifacts written to: {outcome['output_dir']}")


@app.command()
def analyze(
    incident_directory: Path = typer.Argument(..., help="Directory containing incident logs and context files."),
    output_dir: Path | None = typer.Option(None, "--output-dir", help="Override reports root directory."),
    confirm_save_memory: bool = typer.Option(
        False, "--save-memory", help="Explicitly persist verified summary to episodic SQLite/FTS5 memory."
    ),
    project_root: Path | None = typer.Option(None, "--project-root", help="Project root directory."),
) -> None:
    settings = get_settings(project_root)
    try:
        outcome = execute_incident_workflow(
            input_dir=incident_directory,
            settings=settings,
            output_dir=output_dir,
            offline_mock=False,
        )
    except OllamaUnavailableError as exc:
        typer.echo(f"ERROR: {exc}", err=True)
        raise typer.Exit(code=1) from exc

    typer.echo(f"Run ID: {outcome['run_id']} | Trace ID: {outcome['trace_id']}")
    typer.echo(f"Triage: {outcome['triage'].incident_type} ({outcome['triage'].severity})")
    typer.echo(f"Verification: {outcome['verification'].status}")
    typer.echo(f"Validation valid: {outcome['validation'].valid}")
    typer.echo(f"Output directory: {outcome['output_dir']}")

    if confirm_save_memory:
        out_path = Path(outcome["output_dir"])
        analysis = json.loads((out_path / "analysis.json").read_text(encoding="utf-8"))
        evidence_items = json.loads((out_path / "evidence.json").read_text(encoding="utf-8"))
        hyps = analysis["investigation"].get("hypotheses", [])
        root_cause = hyps[0]["statement"] if hyps else "Not established"
        err_excerpts = [
            str(ev.get("excerpt", ""))[:120]
            for ev in evidence_items
            if (ev.get("severity") or "").upper() in {"ERROR", "CRITICAL", "FATAL"}
        ][:5]
        signatures = list(analysis["triage"].get("matched_rules", [])) + err_excerpts
        store = EpisodicMemoryStore(settings.resolve_path(settings.memory_db_path))
        store.save_incident(
            incident_id=analysis["incident_id"],
            service=", ".join(analysis["triage"].get("affected_services", [])) or "unknown",
            incident_type=analysis["triage"]["incident_type"],
            severity=analysis["triage"]["severity"],
            root_cause=root_cause,
            error_signatures="; ".join(signatures),
            postmortem_summary=analysis["investigation"].get("summary", ""),
            evidence_ids=analysis["investigation"].get("supporting_evidence_ids", []),
            confirmed_by_user=True,
        )
        typer.echo("Saved incident summary to episodic memory (user confirmed).")


@app.command("eval")
def eval_cmd(
    project_root: Path | None = typer.Option(None, "--project-root", help="Project root directory."),
) -> None:
    settings = get_settings(project_root)
    result = run_eval_suite(settings)
    typer.echo(f"Eval report written to: {result['results_path']}")
    typer.echo(json.dumps(result["aggregates"], indent=2))
    if not result["ollama_healthy"]:
        typer.echo("BLOCKED: Ollama endpoint is unavailable; cases marked BLOCKED (no mock fallback).")
        raise typer.Exit(code=1)


@memory_app.command("list")
def memory_list(
    limit: int = typer.Option(20, "--limit", help="Maximum records to display."),
    project_root: Path | None = typer.Option(None, "--project-root", help="Project root directory."),
) -> None:
    settings = get_settings(project_root)
    store = EpisodicMemoryStore(settings.resolve_path(settings.memory_db_path))
    items = store.list_incidents(limit=limit)
    if not items:
        typer.echo("Episodic memory is empty.")
        return
    for item in items:
        typer.echo(
            f"{item['incident_id']} | {item['severity']} | {item['incident_type']} | "
            f"{item['service']} | {item['root_cause']}"
        )


@memory_app.command("search")
def memory_search(
    query: str = typer.Argument(..., help="FTS5 search query."),
    limit: int = typer.Option(5, "--limit", help="Maximum matches to return."),
    project_root: Path | None = typer.Option(None, "--project-root", help="Project root directory."),
) -> None:
    settings = get_settings(project_root)
    store = EpisodicMemoryStore(settings.resolve_path(settings.memory_db_path))
    matches = store.search_incidents(query=query, limit=limit)
    if not matches:
        typer.echo(f"No episodic memory entries matched '{query}'.")
        return
    for m in matches:
        typer.echo(
            f"{m['incident_id']} ({m['severity']}, {m['service']}): {m['root_cause']} "
            f"[signatures: {m['error_signatures']}]"
        )


@observability_app.command("report")
def observability_report(
    assets_dir: Path | None = typer.Option(None, "--assets-dir", help="Output directory for static PNG charts."),
    project_root: Path | None = typer.Option(None, "--project-root", help="Project root directory."),
) -> None:
    settings = get_settings(project_root)
    obs_dir = settings.resolve_path(settings.observability_dir)
    store = ObservabilityStore(obs_dir / "metrics.db")
    latest = store.fetch_latest_run()
    if not latest:
        typer.echo("No runs recorded in observability metrics database yet.")
        raise typer.Exit(code=1)

    target_dir = (assets_dir or (settings.project_root / "docs" / "report" / "assets")).resolve()
    spans_path = obs_dir / "spans.jsonl"
    events_path = obs_dir / "events.jsonl"
    alerts_path = obs_dir / "alerts.jsonl"

    charts = render_observability_charts(
        run_data=latest,
        spans_path=spans_path,
        output_dir=target_dir,
    )
    html_dash = export_observability_html(
        run_data=latest,
        spans_path=spans_path,
        events_path=events_path,
        alerts_path=alerts_path,
        output_dir=target_dir,
    )
    typer.echo(
        format_observability_dashboard(
            run_data=latest,
            spans_path=spans_path,
            events_path=events_path,
            alerts_path=alerts_path,
        )
    )
    typer.echo("")
    for ch in charts:
        typer.echo(f"  Chart saved: {ch}")
    typer.echo(f"  HTML dashboard saved: {html_dash}")


@report_app.command("build")
def report_build(
    project_root: Path | None = typer.Option(None, "--project-root", help="Project root directory."),
) -> None:
    settings = get_settings(project_root)
    md_path = settings.project_root / "docs" / "report" / "Incident_Analyst_Report.md"
    pdf_path = settings.project_root / "docs" / "report" / "Incident_Analyst_Report.pdf"
    built = build_project_pdf(md_path, pdf_path)
    typer.echo(f"Generated PDF report: {built}")


def main() -> None:
    app()


if __name__ == "__main__":
    main()

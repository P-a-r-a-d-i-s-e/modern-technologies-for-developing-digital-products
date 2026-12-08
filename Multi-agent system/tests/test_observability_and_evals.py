import json
from pathlib import Path

from incident_analyst.config import Settings
from incident_analyst.evals.runner import run_eval_suite
from incident_analyst.graph import execute_incident_workflow
from incident_analyst.observability.dashboard import (
    export_observability_html,
    format_observability_dashboard,
    render_observability_charts,
)
from incident_analyst.observability.metrics import ObservabilityStore

PROJECT_ROOT = Path(__file__).resolve().parents[1]


def test_observability_persists_spans_and_renders_charts(tmp_path: Path) -> None:
    settings = Settings(
        project_root=PROJECT_ROOT,
        reports_dir=tmp_path / "reports",
        memory_db_path=tmp_path / "memory.db",
        checkpoint_db_path=tmp_path / "checkpoints.db",
        observability_dir=tmp_path / "obs",
    )
    sample = PROJECT_ROOT / "data" / "samples" / "incident-001"
    outcome = execute_incident_workflow(input_dir=sample, settings=settings, offline_mock=True)

    spans_file = tmp_path / "obs" / "spans.jsonl"
    events_file = tmp_path / "obs" / "events.jsonl"
    alerts_file = tmp_path / "obs" / "alerts.jsonl"
    assert spans_file.exists()
    spans = [json.loads(line) for line in spans_file.read_text(encoding="utf-8").splitlines() if line.strip()]
    assert any(s["trace_id"] == outcome["trace_id"] for s in spans)

    store = ObservabilityStore(tmp_path / "obs" / "metrics.db")
    latest = store.fetch_latest_run()
    assert latest is not None

    charts = render_observability_charts(
        run_data=latest,
        spans_path=spans_file,
        output_dir=tmp_path / "charts",
    )
    assert len(charts) == 4
    for ch in charts:
        assert ch.exists() and ch.stat().st_size > 0

    summary = format_observability_dashboard(
        run_data=latest,
        spans_path=spans_file,
        events_path=events_file,
        alerts_path=alerts_file,
    )
    assert "OBSERVABILITY DASHBOARD" in summary
    assert "OpenTelemetry Spans" in summary

    html_file = export_observability_html(
        run_data=latest,
        spans_path=spans_file,
        events_path=events_file,
        alerts_path=alerts_file,
        output_dir=tmp_path / "charts",
    )
    assert html_file.exists() and "Model Calls" in html_file.read_text(encoding="utf-8")


def test_eval_suite_marks_blocked_when_ollama_unreachable(tmp_path: Path) -> None:
    settings = Settings(
        project_root=PROJECT_ROOT,
        ollama_base_url="http://127.0.0.1:19999",
        data_dir=PROJECT_ROOT / "data",
        memory_db_path=tmp_path / "memory.db",
        checkpoint_db_path=tmp_path / "checkpoints.db",
        observability_dir=tmp_path / "obs",
    )
    # Write eval results to tmp_path by temporarily overriding data_dir copy?
    # Better: verify directly against a temporary eval copy so repo results stay clean.
    eval_copy = tmp_path / "data" / "eval" / "cases"
    eval_copy.mkdir(parents=True)
    src_cases = PROJECT_ROOT / "data" / "eval" / "cases"
    for case_dir in src_cases.iterdir():
        if case_dir.is_dir():
            target = eval_copy / case_dir.name
            target.mkdir()
            (target / "expected.json").write_text(
                (case_dir / "expected.json").read_text(encoding="utf-8"), encoding="utf-8"
            )
            (target / "input").mkdir()
    settings.data_dir = tmp_path / "data"
    res = run_eval_suite(settings)
    assert res["aggregates"]["total_cases"] == 10
    assert res["aggregates"]["blocked_cases"] == 10

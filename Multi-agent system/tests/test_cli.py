from pathlib import Path

from typer.testing import CliRunner

from incident_analyst.cli import app

runner = CliRunner()
PROJECT_ROOT = Path(__file__).resolve().parents[1]


def test_cli_help() -> None:
    res = runner.invoke(app, ["--help"])
    assert res.exit_code == 0
    assert "incident-analyst" in res.stdout or "Local multi-agent CLI" in res.stdout


def test_cli_doctor(tmp_path: Path) -> None:
    res = runner.invoke(app, ["doctor", "--project-root", str(PROJECT_ROOT)])
    assert res.exit_code == 0
    assert "SQLite + FTS5" in res.stdout


def test_cli_demo_offline(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("REPORTS_DIR", str(tmp_path / "reports"))
    monkeypatch.setenv("MEMORY_DB_PATH", str(tmp_path / "memory.db"))
    monkeypatch.setenv("CHECKPOINT_DB_PATH", str(tmp_path / "checkpoints.db"))
    monkeypatch.setenv("OBSERVABILITY_DIR", str(tmp_path / "obs"))

    res = runner.invoke(app, ["demo", "--offline", "--project-root", str(PROJECT_ROOT)])
    assert res.exit_code == 0, res.stdout
    assert "OFFLINE MOCK DEMO" in res.stdout
    assert (tmp_path / "reports" / "incident-001" / "postmortem.md").exists()


def test_cli_analyze_fails_without_ollama(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("OLLAMA_BASE_URL", "http://127.0.0.1:19999")
    monkeypatch.setenv("REPORTS_DIR", str(tmp_path / "reports"))
    monkeypatch.setenv("MEMORY_DB_PATH", str(tmp_path / "memory.db"))
    monkeypatch.setenv("CHECKPOINT_DB_PATH", str(tmp_path / "checkpoints.db"))
    monkeypatch.setenv("OBSERVABILITY_DIR", str(tmp_path / "obs"))

    sample = PROJECT_ROOT / "data" / "samples" / "incident-001"
    res = runner.invoke(app, ["analyze", str(sample), "--project-root", str(PROJECT_ROOT)])
    assert res.exit_code != 0
    assert "Ollama" in res.output

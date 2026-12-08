from pathlib import Path

import pytest

from incident_analyst.ingestion.loader import discover_incident_files
from incident_analyst.ingestion.normalizer import normalize_raw_events
from incident_analyst.ingestion.parsers import parse_incident_file
from incident_analyst.ingestion.redaction import redact_secrets
from incident_analyst.tools.files import read_incident_file


def test_secret_redaction() -> None:
    raw = (
        "Authorization: Bearer abcdefghijklmnop123456 "
        "api_key=sk-secretkey1234567890abcdef "
        "postgres://user:supersecret@db.internal:5432/app"
    )
    cleaned, count = redact_secrets(raw)
    assert count >= 3
    assert "abcdefghijklmnop123456" not in cleaned
    assert "sk-secretkey1234567890abcdef" not in cleaned
    assert "supersecret" not in cleaned


def test_path_traversal_and_symlink_blocked(tmp_path: Path, monkeypatch) -> None:
    inc = tmp_path / "inc"
    inc.mkdir()
    outside = tmp_path / "secret.txt"
    outside.write_text("top_secret", encoding="utf-8")
    (inc / "ok.log").write_text("2026-11-28T10:00:00Z INFO service=api msg=ok", encoding="utf-8")
    link = inc / "escape.log"

    try:
        link.symlink_to(outside)
    except OSError as exc:
        if getattr(exc, "winerror", None) != 1314:
            raise
        link.write_text("simulated_symlink", encoding="utf-8")
        orig_is_symlink = Path.is_symlink
        monkeypatch.setattr(
            Path,
            "is_symlink",
            lambda self: True if self == link else orig_is_symlink(self),
        )

    manifest = discover_incident_files(inc)
    assert len(manifest.files) == 1
    assert any("symlink rejected" in r for r in manifest.rejected_files)

    with pytest.raises(PermissionError):
        read_incident_file(inc, "../secret.txt")


def test_malformed_json_does_not_crash_pipeline(tmp_path: Path) -> None:
    inc = tmp_path / "inc"
    inc.mkdir()
    (inc / "broken.json").write_text("{invalid json", encoding="utf-8")
    (inc / "app.log").write_text("2026-11-28T10:00:00Z ERROR service=api msg=boom", encoding="utf-8")

    recs_bad, errs_bad = parse_incident_file(inc, "broken.json")
    assert recs_bad == []
    assert len(errs_bad) == 1

    recs_ok, errs_ok = parse_incident_file(inc, "app.log")
    assert len(recs_ok) == 1
    assert errs_ok == []


def test_missing_timestamp_never_fabricated(tmp_path: Path) -> None:
    inc = tmp_path / "inc"
    inc.mkdir()
    (inc / "raw.log").write_text(
        "ERROR service=auth msg=missing_ts\nbad-ts WARN service=auth msg=bad", encoding="utf-8"
    )

    recs, _ = parse_incident_file(inc, "raw.log")
    normalized, truncated = normalize_raw_events(recs)
    assert truncated == 0
    assert normalized[0].timestamp is None
    assert normalized[0].timestamp_issue == "missing_timestamp"
    assert normalized[1].timestamp is None
    assert "unparseable_timestamp" in (normalized[1].timestamp_issue or "")

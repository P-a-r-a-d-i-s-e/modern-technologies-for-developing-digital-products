from pathlib import Path
from typing import Any

from incident_analyst.ingestion.loader import ALLOWED_EXTENSIONS, discover_incident_files
from incident_analyst.ingestion.parsers import parse_incident_file
from incident_analyst.ingestion.redaction import redact_secrets
from incident_analyst.schemas import InputManifest


def list_incident_files(
    input_dir: Path,
    max_files: int = 50,
    max_file_size_bytes: int = 1_048_576,
) -> InputManifest:
    return discover_incident_files(
        input_dir=input_dir,
        max_files=max_files,
        max_file_size_bytes=max_file_size_bytes,
    )


def read_incident_file(
    input_dir: Path,
    relative_path: str,
    max_chars: int = 8000,
) -> str:
    root = input_dir.resolve(strict=True)
    candidate = (root / relative_path).resolve()
    if candidate.is_symlink() or not candidate.is_relative_to(root):
        raise PermissionError(f"Path traversal or symlink blocked: {relative_path}")
    if candidate.suffix.lower() not in ALLOWED_EXTENSIONS:
        raise ValueError(f"Disallowed file extension: {candidate.suffix}")
    if not candidate.exists() or not candidate.is_file():
        raise FileNotFoundError(f"File not found: {relative_path}")
    raw = candidate.read_text(encoding="utf-8", errors="replace")[:max_chars]
    redacted, _ = redact_secrets(raw)
    return redacted


def parse_log_file(input_dir: Path, relative_path: str) -> tuple[list[dict[str, Any]], list[str]]:
    return parse_incident_file(input_dir, relative_path)


def parse_json_file(input_dir: Path, relative_path: str) -> tuple[list[dict[str, Any]], list[str]]:
    return parse_incident_file(input_dir, relative_path)


def parse_csv_file(input_dir: Path, relative_path: str) -> tuple[list[dict[str, Any]], list[str]]:
    return parse_incident_file(input_dir, relative_path)

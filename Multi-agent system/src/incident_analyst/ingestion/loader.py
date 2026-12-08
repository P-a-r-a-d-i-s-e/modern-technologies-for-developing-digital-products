import hashlib
from pathlib import Path

from incident_analyst.schemas import InputFileInfo, InputManifest

ALLOWED_EXTENSIONS = {".log", ".txt", ".json", ".csv", ".md"}


def _is_within_root(candidate: Path, root: Path) -> bool:
    try:
        resolved = candidate.resolve(strict=True)
        return resolved.is_relative_to(root)
    except OSError:
        return False


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        while chunk := handle.read(65536):
            digest.update(chunk)
    return digest.hexdigest()


def discover_incident_files(
    input_dir: Path,
    max_files: int = 50,
    max_file_size_bytes: int = 1_048_576,
) -> InputManifest:
    if not input_dir.exists() or not input_dir.is_dir():
        raise ValueError(f"Incident directory does not exist or is not a directory: {input_dir}")
    if input_dir.is_symlink():
        raise ValueError(f"Symlink root directories are not permitted: {input_dir}")

    root_resolved = input_dir.resolve(strict=True)
    files: list[InputFileInfo] = []
    rejected: list[str] = []
    total_bytes = 0

    candidates = sorted(root_resolved.rglob("*"), key=lambda p: str(p.relative_to(root_resolved)))
    for candidate in candidates:
        rel = str(candidate.relative_to(root_resolved)).replace("\\", "/")
        if candidate.is_symlink():
            rejected.append(f"{rel}: symlink rejected")
            continue
        if candidate.is_dir():
            continue
        if not _is_within_root(candidate, root_resolved):
            rejected.append(f"{rel}: path escape rejected")
            continue

        ext = candidate.suffix.lower()
        if ext not in ALLOWED_EXTENSIONS:
            rejected.append(f"{rel}: unsupported extension {ext or '<none>'}")
            continue

        size = candidate.stat().st_size
        if size > max_file_size_bytes:
            rejected.append(f"{rel}: exceeds size limit ({size} > {max_file_size_bytes} bytes)")
            continue

        if len(files) >= max_files:
            rejected.append(f"{rel}: exceeds max file limit ({max_files})")
            continue

        files.append(
            InputFileInfo(
                filename=candidate.name,
                relative_path=rel,
                extension=ext,
                size_bytes=size,
                sha256=_sha256_file(candidate),
            )
        )
        total_bytes += size

    return InputManifest(
        incident_id=root_resolved.name,
        root_dir=str(root_resolved),
        files=files,
        rejected_files=rejected,
        total_size_bytes=total_bytes,
    )

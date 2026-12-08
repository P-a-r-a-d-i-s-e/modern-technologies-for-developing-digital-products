import re

_PATTERNS: list[tuple[re.Pattern[str], str]] = [
    (re.compile(r"(?i)(authorization\s*[:=]\s*bearer\s+)[A-Za-z0-9\-._~+/]+=*"), r"\1[REDACTED_TOKEN]"),
    (re.compile(r"(?i)(bearer\s+)[A-Za-z0-9\-._~+/]{16,}=*"), r"\1[REDACTED_TOKEN]"),
    (re.compile(r"\beyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{4,}\b"), "[REDACTED_JWT]"),
    (
        re.compile(r"\b(?:sk-[A-Za-z0-9]{16,}|ghp_[A-Za-z0-9]{20,}|AIza[0-9A-Za-z\-_]{20,}|AKIA[0-9A-Z]{16})\b"),
        "[REDACTED_KEY]",
    ),
    (re.compile(r"(?i)([a-z][a-z0-9+.-]*://[^:\s/]+:)([^@\s]+)(@[^\s]+)"), r"\1[REDACTED_PASSWORD]\3"),
    (
        re.compile(
            r'(?i)(["\']?(?:password|passwd|pwd|secret|api_key|apikey|token|access_token|private_key)["\']?\s*[:=]\s*["\']?)([^"\'\s,;}{]+)'
        ),
        r"\1[REDACTED]",
    ),
]


def redact_secrets(text: str) -> tuple[str, int]:
    if not text:
        return text, 0
    total_count = 0
    redacted = text
    for pattern, replacement in _PATTERNS:
        redacted, count = pattern.subn(replacement, redacted)
        total_count += count
    return redacted, total_count

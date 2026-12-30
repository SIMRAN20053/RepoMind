"""Security utilities: secret redaction, finding detection, safe paths, and URL sanitization."""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path
from typing import List, Pattern, Tuple

REDACTED = "[REDACTED]"


@dataclass(frozen=True)
class SecretFinding:
    """Metadata-only finding for a suspicious credential pattern (never stores secret value)."""

    pattern_name: str
    file_path: str
    line_number: int


class SecretRedactor:
    """Detects and redacts sensitive secrets from text before logging, LLM prompts, or reports."""

    _PATTERNS: Tuple[Tuple[str, Pattern[str]], ...] = (
        (
            "Private Key Block",
            re.compile(
                r"-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----[\s\S]*?-----END [A-Z0-9 ]*PRIVATE KEY-----",
                re.MULTILINE,
            ),
        ),
        ("OpenAI API Key", re.compile(r"\bsk-(?:proj-|svcacct-)?[A-Za-z0-9_-]{20,}\b")),
        (
            "GitHub Token",
            re.compile(r"\b(?:ghp|gho|ghu|ghs|ghr)_[A-Za-z0-9]{20,}\b|\bgithub_pat_[A-Za-z0-9_]{22,}\b"),
        ),
        ("AWS Access Key", re.compile(r"\b(?:AKIA|ASIA)[0-9A-Z]{16}\b")),
        ("Google API Key", re.compile(r"\bAIza[0-9A-Za-z\-_]{35}\b")),
        ("Slack Token", re.compile(r"\bxox[baprs]-[0-9A-Za-z\-]{10,}\b")),
        ("Stripe Secret Key", re.compile(r"\b(?:sk|rk)_live_[0-9a-zA-Z]{20,}\b")),
        (
            "Bearer Token",
            re.compile(r"(?i)(Bearer\s+)[A-Za-z0-9\-._~+/]+=*"),
        ),
        (
            "URL Embedded Credentials",
            re.compile(r"(https?://)([^:/\s@]+):([^@/\s]+)@"),
        ),
        (
            "Hardcoded Secret Assignment",
            re.compile(
                r"""(?i)\b(api[_-]?key|secret[_-]?key|client[_-]?secret|access[_-]?token|auth[_-]?token|password|passwd|db[_-]?password|private[_-]?key)\b(\s*[:=]\s*)(["'])([^"'\n]{8,})(\3)"""
            ),
        ),
    )

    _SAFE_VALUE_HINTS = (
        "your_",
        "example",
        "placeholder",
        "changeme",
        "replace_me",
        "xxx",
        "dummy",
        "test_",
        "fake_",
        "mock_",
        "<",
        "${",
        "os.getenv",
        "process.env",
        REDACTED.lower(),
    )

    def redact(self, text: str) -> str:
        """Return text with matching secrets replaced by `[REDACTED]`."""
        if not text:
            return text
        result = text
        for name, pattern in self._PATTERNS:
            if name == "Bearer Token":
                result = pattern.sub(rf"\1{REDACTED}", result)
            elif name == "URL Embedded Credentials":
                result = pattern.sub(rf"\1{REDACTED}:{REDACTED}@", result)
            elif name == "Hardcoded Secret Assignment":
                result = pattern.sub(self._replace_assignment, result)
            else:
                result = pattern.sub(f"{REDACTED}", result)
        return result

    def _replace_assignment(self, match: re.Match[str]) -> str:
        key, sep, quote, value, end_quote = match.groups()
        if self._is_likely_placeholder(value):
            return match.group(0)
        return f"{key}{sep}{quote}{REDACTED}{end_quote}"

    def _is_likely_placeholder(self, value: str) -> bool:
        lowered = value.strip().lower()
        return any(hint in lowered for hint in self._SAFE_VALUE_HINTS)

    def scan_text(self, text: str, file_path: str) -> List[SecretFinding]:
        """Scan text line-by-line and return metadata-only findings without secret values."""
        findings: List[SecretFinding] = []
        if not text:
            return findings

        for line_no, line in enumerate(text.splitlines(), start=1):
            for name, pattern in self._PATTERNS:
                if name in {"Bearer Token", "URL Embedded Credentials"}:
                    continue
                for match in pattern.finditer(line):
                    if name == "Hardcoded Secret Assignment":
                        val = match.group(4)
                        if self._is_likely_placeholder(val):
                            continue
                    findings.append(
                        SecretFinding(
                            pattern_name=name,
                            file_path=file_path,
                            line_number=line_no,
                        )
                    )
                    break  # One finding per pattern per line
        return findings


def is_safe_path(base_dir: Path, target_path: Path) -> bool:
    """Return True iff target_path resolves strictly within base_dir (prevents path traversal)."""
    try:
        resolved_base = base_dir.resolve()
        resolved_target = target_path.resolve()
        resolved_target.relative_to(resolved_base)
        return True
    except (ValueError, OSError):
        return False


def sanitize_github_url(url: str) -> str:
    """Strip any embedded credentials, query strings, or fragments from a URL."""
    redacted = re.sub(r"(https?://)[^@/]+@", r"\1", url.strip())
    redacted = redacted.split("?", 1)[0].split("#", 1)[0]
    return redacted


def estimate_tokens(text: str, model: str = "cl100k_base") -> int:
    """Estimate token count using tiktoken when available, else character heuristic."""
    if not text:
        return 0
    try:
        import tiktoken

        if model == "cl100k_base":
            enc = tiktoken.get_encoding("cl100k_base")
        else:
            try:
                enc = tiktoken.encoding_for_model(model)
            except KeyError:
                enc = tiktoken.get_encoding("cl100k_base")
        return len(enc.encode(text, disallowed_special=()))
    except Exception:
        return max(1, len(text) // 4)

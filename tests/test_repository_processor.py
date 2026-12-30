"""Tests for RepositoryFileProcessor filtering, binary skipping, size limits, and redaction."""

from __future__ import annotations

from pathlib import Path

from backend.services.repository_processor import RepositoryFileProcessor


def test_processor_filters_ignored_dirs_binaries_and_oversized(test_settings, sample_repo: Path):
    processor = RepositoryFileProcessor(test_settings)
    result = processor.process(sample_repo)

    paths = {f.path for f in result.files}

    # Expected extracted files
    assert "README.md" in paths
    assert "main.py" in paths
    assert "services/auth.py" in paths
    assert "web/server.js" in paths
    assert ".env.example" in paths
    assert "pyproject.toml" in paths
    assert "requirements.txt" in paths

    # Ignored dirs, binaries, .env, and oversized file must be excluded
    assert not any(p.startswith(".git/") for p in paths)
    assert not any(p.startswith("node_modules/") for p in paths)
    assert not any(p.startswith("__pycache__/") for p in paths)
    assert not any(p.startswith("dist/") for p in paths)
    assert not any(p.startswith("build/") for p in paths)
    assert not any(p.startswith("venv/") for p in paths)
    assert "logo.png" not in paths
    assert "weird.py" not in paths
    assert ".env" not in paths
    assert "huge.py" not in paths

    # Secret redaction check
    leak_file = next(f for f in result.files if f.path == "services/config_leak.py")
    assert "sk-test1234567890abcdefghijklmnop" not in leak_file.content
    assert "SuperSecretDemoPassword99" not in leak_file.content
    assert "[REDACTED]" in leak_file.content
    assert len(result.secret_findings) >= 2

"""Tests for GitHub URL validation, security utilities, and secret redaction."""

from __future__ import annotations

from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from backend.core.exceptions import InvalidRepositoryURLError, RepositoryAccessError
from backend.services.github_loader import GitHubRepositoryLoader
from backend.utils.security import SecretRedactor, is_safe_path, sanitize_github_url


class TestGitHubURLValidation:
    def test_valid_https_urls(self, test_settings):
        loader = GitHubRepositoryLoader(test_settings)
        parsed = loader.parse_and_validate_url("https://github.com/tiangolo/fastapi")
        assert parsed.owner == "tiangolo"
        assert parsed.repo == "fastapi"
        assert parsed.canonical_url == "https://github.com/tiangolo/fastapi"

        parsed_git = loader.parse_and_validate_url("https://github.com/owner/my-repo.git/")
        assert parsed_git.owner == "owner"
        assert parsed_git.repo == "my-repo"

    @pytest.mark.parametrize(
        "bad_url",
        [
            "",
            "not-a-url",
            "https://gitlab.com/owner/repo",
            "git@github.com:owner/repo.git",
            "file:///etc/passwd",
            "https://github.com/onlyowner",
            "https://github.com/../secret",
            "https://github.com/owner/repo$bad",
        ],
    )
    def test_invalid_urls_rejected(self, test_settings, bad_url: str):
        loader = GitHubRepositoryLoader(test_settings)
        with pytest.raises(InvalidRepositoryURLError):
            loader.parse_and_validate_url(bad_url)

    def test_fetch_metadata_404_raises_access_error(self, test_settings):
        loader = GitHubRepositoryLoader(test_settings)
        parsed = loader.parse_and_validate_url("https://github.com/nope/missing")
        mock_resp = MagicMock(status_code=404)
        with patch("httpx.Client.get", return_value=mock_resp):
            with pytest.raises(RepositoryAccessError):
                loader.fetch_metadata(parsed)

    def test_sanitize_strips_embedded_credentials(self):
        cleaned = sanitize_github_url("https://user:ghp_secret@github.com/owner/repo?foo=bar#frag")
        assert cleaned == "https://github.com/owner/repo"


class TestSecurityUtilities:
    def test_secret_redactor_masks_and_reports_without_leaking(self):
        redactor = SecretRedactor()
        raw = (
            'API_KEY = "sk-proj-1234567890abcdefghijklmnop"\n'
            'GH = "ghp_1234567890abcdefghijklmnop"\n'
            'PASSWORD = "MyProductionPassword123!"\n'
            'EXAMPLE = "your_openai_api_key_here"\n'
        )
        redacted = redactor.redact(raw)
        assert "sk-proj-1234567890abcdefghijklmnop" not in redacted
        assert "ghp_1234567890abcdefghijklmnop" not in redacted
        assert "MyProductionPassword123!" not in redacted
        assert "[REDACTED]" in redacted
        assert "your_openai_api_key_here" in redacted

        findings = redactor.scan_text(raw, "config.py")
        assert len(findings) >= 3
        assert all(f.file_path == "config.py" for f in findings)

    def test_is_safe_path_blocks_traversal(self, tmp_path: Path):
        base = tmp_path / "repo"
        base.mkdir()
        assert is_safe_path(base, base / "main.py") is True
        assert is_safe_path(base, base / ".." / "outside.py") is False

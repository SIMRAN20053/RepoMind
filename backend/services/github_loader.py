"""GitHub repository URL validation, REST metadata fetching, and safe shallow cloning."""

from __future__ import annotations

import base64
import logging
import os
import re
import shutil
import stat
import subprocess
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, Dict, Optional
from urllib.parse import urlparse

import git
import httpx

from backend.core.config import Settings, get_settings
from backend.core.exceptions import (
    InvalidRepositoryURLError,
    RepositoryAccessError,
    RepositorySizeLimitError,
)
from backend.models.schemas import RepositoryMetadata
from backend.utils.security import SecretRedactor, sanitize_github_url

logger = logging.getLogger(__name__)

_SEGMENT_PATTERN = re.compile(r"^[A-Za-z0-9_.\-]+$")


@dataclass(frozen=True)
class ParsedGitHubURL:
    owner: str
    repo: str
    canonical_url: str

    @property
    def full_name(self) -> str:
        return f"{self.owner}/{self.repo}"


def _force_remove_readonly(func: Callable[..., Any], path: str, exc_info: Any) -> None:
    """Windows-safe rmtree error handler for read-only `.git` object files."""
    try:
        os.chmod(path, stat.S_IWRITE)
        func(path)
    except OSError:
        pass


class GitHubRepositoryLoader:
    """Validates GitHub URLs, fetches metadata via REST API, and clones repositories safely."""

    def __init__(
        self,
        settings: Optional[Settings] = None,
        redactor: Optional[SecretRedactor] = None,
    ) -> None:
        self._settings = settings or get_settings()
        self._redactor = redactor or SecretRedactor()

    def parse_and_validate_url(self, raw_url: str) -> ParsedGitHubURL:
        """Validate that `raw_url` points strictly to a GitHub repository."""
        if not raw_url or not isinstance(raw_url, str):
            raise InvalidRepositoryURLError("Repository URL must be a non-empty string.")

        cleaned = sanitize_github_url(raw_url.strip())
        parsed = urlparse(cleaned)

        if parsed.scheme not in {"http", "https"}:
            raise InvalidRepositoryURLError(
                "Only HTTP/HTTPS GitHub repository URLs are supported (e.g. https://github.com/owner/repo)."
            )

        host = (parsed.hostname or "").lower()
        if host not in {"github.com", "www.github.com"}:
            raise InvalidRepositoryURLError(
                f"Unsupported host '{host}'. Only github.com repositories are supported."
            )

        parts = [p for p in parsed.path.split("/") if p]
        if len(parts) < 2:
            raise InvalidRepositoryURLError(
                "GitHub URL must include both owner and repository name (e.g. https://github.com/owner/repo)."
            )

        owner = parts[0]
        repo = parts[1]
        if repo.endswith(".git"):
            repo = repo[:-4]

        if not owner or not repo:
            raise InvalidRepositoryURLError("Invalid GitHub owner or repository name.")

        if owner in {".", ".."} or repo in {".", ".."}:
            raise InvalidRepositoryURLError("Invalid path segments in GitHub URL.")

        if not _SEGMENT_PATTERN.match(owner) or not _SEGMENT_PATTERN.match(repo):
            raise InvalidRepositoryURLError(
                "GitHub owner and repository names may only contain letters, numbers, '.', '-', and '_'."
            )

        canonical_url = f"https://github.com/{owner}/{repo}"
        return ParsedGitHubURL(owner=owner, repo=repo, canonical_url=canonical_url)

    def fetch_metadata(
        self,
        parsed: ParsedGitHubURL,
        token: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Fetch repository metadata from the GitHub REST API (non-fatal on rate limits)."""
        api_url = f"{self._settings.github_api_base.rstrip('/')}/repos/{parsed.owner}/{parsed.repo}"
        headers = {
            "Accept": "application/vnd.github+json",
            "User-Agent": "RepoMind-Analyzer/1.0",
            "X-GitHub-Api-Version": "2022-11-28",
        }
        effective_token = (token or self._settings.github_token or "").strip()
        if effective_token:
            headers["Authorization"] = f"Bearer {effective_token}"

        try:
            with httpx.Client(timeout=15.0, follow_redirects=True) as client:
                resp = client.get(api_url, headers=headers)
        except httpx.RequestError as exc:
            logger.warning("GitHub metadata API unreachable for %s: %s", parsed.full_name, exc)
            return {}

        if resp.status_code == 404:
            if effective_token:
                raise RepositoryAccessError(
                    f"Repository '{parsed.full_name}' not found or token lacks access.",
                    status_code=404,
                )
            raise RepositoryAccessError(
                f"Repository '{parsed.full_name}' not found (it may be private or does not exist).",
                status_code=404,
            )

        if resp.status_code == 401:
            raise RepositoryAccessError(
                "GitHub authentication failed. Please check your access token.",
                status_code=401,
            )

        if resp.status_code == 403:
            logger.warning("GitHub API returned 403 for %s (possibly rate-limited); continuing with git clone.", parsed.full_name)
            return {}

        if resp.status_code >= 400:
            logger.warning("GitHub API returned %d for %s", resp.status_code, parsed.full_name)
            return {}

        data = resp.json()
        size_kb = int(data.get("size") or 0)
        max_kb = self._settings.max_repo_size_mb * 1024
        if size_kb > max_kb:
            raise RepositorySizeLimitError(
                f"Repository '{parsed.full_name}' is ~{size_kb / 1024:.1f} MB, "
                f"exceeding the configured limit of {self._settings.max_repo_size_mb} MB."
            )

        license_obj = data.get("license") or {}
        return {
            "default_branch": data.get("default_branch"),
            "description": data.get("description"),
            "stars": data.get("stargazers_count"),
            "forks": data.get("forks_count"),
            "open_issues": data.get("open_issues_count"),
            "license_name": license_obj.get("spdx_id") or license_obj.get("name"),
            "topics": data.get("topics") or [],
            "is_private": bool(data.get("private", False)),
            "size_kb": size_kb,
        }

    def clone_repository(
        self,
        parsed: ParsedGitHubURL,
        token: Optional[str] = None,
        target_dir: Optional[Path] = None,
    ) -> tuple[Path, Optional[str]]:
        """Shallow-clone the repository to a temporary directory and return (path, commit_sha)."""
        clone_root = Path(
            target_dir or tempfile.mkdtemp(prefix=f"repomind_{parsed.owner}_{parsed.repo}_")
        )
        effective_token = (token or self._settings.github_token or "").strip()
        clone_url = f"{parsed.canonical_url}.git"

        env = os.environ.copy()
        env["GIT_TERMINAL_PROMPT"] = "0"
        env["GIT_LFS_SKIP_SMUDGE"] = "1"

        cmd_args = [
            "git",
            "-c",
            "core.symlinks=false",
            "-c",
            "core.hooksPath=/dev/null",
        ]
        if effective_token:
            basic_b64 = base64.b64encode(f"x-access-token:{effective_token}".encode("utf-8")).decode("ascii")
            cmd_args.extend(["-c", f"http.https://github.com/.extraheader=AUTHORIZATION: basic {basic_b64}"])

        cmd_args.extend(
            [
                "clone",
                "--depth",
                "1",
                "--single-branch",
                "--no-tags",
                clone_url,
                str(clone_root),
            ]
        )

        logger.info("Cloning repository %s (shallow depth=1)", parsed.full_name)
        try:
            proc = subprocess.run(
                cmd_args,
                env=env,
                capture_output=True,
                text=True,
                timeout=self._settings.clone_timeout_seconds,
                check=False,
            )
        except subprocess.TimeoutExpired as exc:
            self.cleanup(clone_root)
            raise RepositoryAccessError(
                f"Cloning '{parsed.full_name}' timed out after {self._settings.clone_timeout_seconds}s.",
                status_code=504,
            ) from exc
        except FileNotFoundError as exc:
            self.cleanup(clone_root)
            raise RepositoryAccessError(
                "Git executable was not found on the system PATH.",
                status_code=500,
            ) from exc

        if proc.returncode != 0:
            self.cleanup(clone_root)
            stderr = self._redactor.redact((proc.stderr or "").strip())
            if effective_token:
                stderr = stderr.replace(effective_token, "[REDACTED]")
            lowered = stderr.lower()
            if "not found" in lowered or "repository not found" in lowered:
                raise RepositoryAccessError(
                    f"Repository '{parsed.full_name}' could not be found.", status_code=404
                )
            if "authentication failed" in lowered or "could not read username" in lowered:
                raise RepositoryAccessError(
                    f"Authentication required to access '{parsed.full_name}'. Provide a valid GitHub token.",
                    status_code=401,
                )
            raise RepositoryAccessError(
                f"Failed to clone '{parsed.full_name}': {stderr or 'Unknown git error.'}",
                status_code=502,
            )

        commit_sha: Optional[str] = None
        try:
            repo = git.Repo(clone_root)
            commit_sha = repo.head.commit.hexsha
            repo.close()
        except Exception as exc:
            logger.debug("Could not read HEAD commit SHA for %s: %s", parsed.full_name, exc)

        # Check on-disk repo size (excluding .git)
        total_bytes = 0
        for root, dirs, files in os.walk(clone_root):
            if ".git" in dirs:
                dirs.remove(".git")
            for fname in files:
                try:
                    total_bytes += (Path(root) / fname).stat().st_size
                except OSError:
                    continue
        if total_bytes > self._settings.max_repo_size_mb * 1024 * 1024:
            self.cleanup(clone_root)
            raise RepositorySizeLimitError(
                f"Cloned repository size ({total_bytes / (1024 * 1024):.1f} MB) exceeds "
                f"configured limit of {self._settings.max_repo_size_mb} MB."
            )

        return clone_root, commit_sha

    def load_repository(
        self,
        repo_url: str,
        analysis_id: str,
        token: Optional[str] = None,
    ) -> tuple[RepositoryMetadata, Path]:
        """Validate URL, fetch metadata, shallow-clone, and return metadata + local path."""
        parsed = self.parse_and_validate_url(repo_url)
        meta_dict = self.fetch_metadata(parsed, token=token)
        clone_path, commit_sha = self.clone_repository(parsed, token=token)

        metadata = RepositoryMetadata(
            analysis_id=analysis_id,
            repo_url=parsed.canonical_url,
            owner=parsed.owner,
            name=parsed.repo,
            full_name=parsed.full_name,
            default_branch=meta_dict.get("default_branch"),
            description=meta_dict.get("description"),
            stars=meta_dict.get("stars"),
            forks=meta_dict.get("forks"),
            open_issues=meta_dict.get("open_issues"),
            license_name=meta_dict.get("license_name"),
            topics=meta_dict.get("topics") or [],
            is_private=bool(meta_dict.get("is_private", False)),
            commit_sha=commit_sha,
        )
        return metadata, clone_path

    def cleanup(self, path: Optional[Path]) -> None:
        """Safely remove a temporary cloned repository directory."""
        if not path or not path.exists():
            return
        try:
            shutil.rmtree(path, onerror=_force_remove_readonly)
        except Exception as exc:
            logger.warning("Failed to clean up temporary directory %s: %s", path, exc)

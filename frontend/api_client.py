"""Typed HTTP client for communicating with the RepoMind FastAPI backend."""

from __future__ import annotations

import os
from typing import Any, Dict, List, Optional

import httpx


class APIClientError(Exception):
    """Raised when a backend API call fails."""

    def __init__(self, message: str, status_code: Optional[int] = None) -> None:
        super().__init__(message)
        self.message = message
        self.status_code = status_code


class RepoMindAPIClient:
    """Thin REST client wrapping RepoMind backend endpoints."""

    def __init__(self, base_url: Optional[str] = None, timeout: float = 120.0) -> None:
        env_url = os.getenv("REPOMIND_API_URL", "http://127.0.0.1:8000")
        self.base_url = (base_url or env_url).rstrip("/")
        self.timeout = timeout

    def _request(self, method: str, path: str, **kwargs: Any) -> Any:
        url = f"{self.base_url}{path}"
        timeout = kwargs.pop("timeout", self.timeout)
        try:
            with httpx.Client(timeout=timeout) as client:
                resp = client.request(method, url, **kwargs)
        except httpx.ConnectError as exc:
            raise APIClientError(
                f"Cannot connect to RepoMind backend at {self.base_url}. "
                "Start it with: uv run uvicorn backend.main:app --reload"
            ) from exc
        except httpx.TimeoutException as exc:
            raise APIClientError(f"Request timed out contacting {self.base_url}.") from exc
        except httpx.RequestError as exc:
            raise APIClientError(f"Network error: {exc}") from exc

        if resp.status_code >= 400:
            detail = resp.text
            try:
                body = resp.json()
                detail = body.get("detail") or detail
            except ValueError:
                pass
            raise APIClientError(str(detail), status_code=resp.status_code)

        content_type = resp.headers.get("content-type", "")
        if "application/json" in content_type:
            return resp.json()
        return resp.text

    def health(self) -> Dict[str, Any]:
        return self._request("GET", "/health", timeout=5.0)

    def get_config_status(self) -> Dict[str, Any]:
        return self._request("GET", "/api/v1/config/status", timeout=5.0)

    def list_analyses(self) -> List[Dict[str, Any]]:
        return self._request("GET", "/api/v1/repositories", timeout=10.0)

    def start_analysis(
        self,
        repo_url: str,
        github_token: Optional[str] = None,
        run_ai_analysis: bool = True,
        build_rag_index: bool = True,
    ) -> Dict[str, Any]:
        payload: Dict[str, Any] = {
            "repo_url": repo_url,
            "run_ai_analysis": run_ai_analysis,
            "build_rag_index": build_rag_index,
            "run_sync": False,
        }
        if github_token:
            payload["github_token"] = github_token
        return self._request("POST", "/api/v1/repositories/analyze", json=payload, timeout=30.0)

    def get_status(self, analysis_id: str) -> Dict[str, Any]:
        return self._request("GET", f"/api/v1/repositories/{analysis_id}/status", timeout=10.0)

    def get_analysis(self, analysis_id: str) -> Dict[str, Any]:
        return self._request("GET", f"/api/v1/repositories/{analysis_id}", timeout=20.0)

    def get_stats(self, analysis_id: str) -> Dict[str, Any]:
        return self._request("GET", f"/api/v1/repositories/{analysis_id}/stats", timeout=15.0)

    def get_file_content(self, analysis_id: str, rel_path: str) -> Dict[str, Any]:
        return self._request(
            "GET",
            f"/api/v1/repositories/{analysis_id}/file",
            params={"path": rel_path},
            timeout=15.0,
        )

    def generate_documentation(self, analysis_id: str, doc_type: str = "all") -> Dict[str, Any]:
        return self._request(
            "POST",
            f"/api/v1/repositories/{analysis_id}/documentation",
            json={"doc_type": doc_type},
            timeout=180.0,
        )

    def build_index(self, analysis_id: str) -> Dict[str, Any]:
        return self._request(
            "POST",
            f"/api/v1/repositories/{analysis_id}/index",
            timeout=180.0,
        )

    def chat(
        self,
        analysis_id: str,
        question: str,
        top_k: int = 8,
        chat_history: Optional[List[Dict[str, str]]] = None,
    ) -> Dict[str, Any]:
        return self._request(
            "POST",
            f"/api/v1/repositories/{analysis_id}/chat",
            json={
                "question": question,
                "top_k": top_k,
                "chat_history": chat_history or [],
            },
            timeout=90.0,
        )

    def get_report(self, analysis_id: str, fmt: str = "markdown") -> str:
        res = self._request(
            "GET",
            f"/api/v1/repositories/{analysis_id}/report",
            params={"format": fmt},
            timeout=30.0,
        )
        if isinstance(res, dict):
            import json

            return json.dumps(res, indent=2)
        return str(res)

    def delete_analysis(self, analysis_id: str) -> Dict[str, Any]:
        return self._request("DELETE", f"/api/v1/repositories/{analysis_id}", timeout=15.0)

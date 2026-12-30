"""Shared Pytest fixtures including a realistic multi-language sample repository."""

from __future__ import annotations

from pathlib import Path
from typing import List

import pytest

from backend.core.config import Settings


@pytest.fixture()
def test_settings(tmp_path: Path) -> Settings:
    settings = Settings(
        gemini_api_key="",
        gemini_model="gemini-3.5-flash-lite",
        embedding_provider="huggingface",
        embedding_model="sentence-transformers/all-MiniLM-L6-v2",
        embedding_device="cpu",
        embedding_batch_size=16,
        github_token="",
        data_dir=tmp_path / "data",
        chroma_persist_dir=tmp_path / "data" / "chroma",
        reports_dir=tmp_path / "reports",
        embedding_cache_path=tmp_path / "data" / "embedding_cache.json",
        analyses_store_path=tmp_path / "data" / "analyses",
        max_file_size_kb=100,
        max_files_analyzed=100,
        chunk_size=600,
        chunk_overlap=100,
        max_chunk_tokens=250,
        rag_top_k=4,
    )
    settings.ensure_directories()
    return settings


@pytest.fixture()
def sample_repo(tmp_path: Path) -> Path:
    """Create a realistic sample repository with Python, JS, config, ignored dirs, binary, and fake secret."""
    repo = tmp_path / "sample_repo"
    repo.mkdir()

    (repo / "README.md").write_text(
        "# Sample API Service\n\nA FastAPI sample service for RepoMind integration tests.\n",
        encoding="utf-8",
    )
    (repo / "requirements.txt").write_text(
        "fastapi>=0.115.0\npydantic>=2.9.0\n# comment\npytest>=8.0\n",
        encoding="utf-8",
    )
    (repo / "pyproject.toml").write_text(
        '[project]\nname = "sample-api"\nversion = "0.1.0"\ndependencies = ["uvicorn>=0.30.0"]\n',
        encoding="utf-8",
    )
    (repo / "main.py").write_text(
        '''"""Entry point for the sample FastAPI app."""
from fastapi import FastAPI
from services.auth import AuthService

app = FastAPI(title="Sample API")
auth = AuthService()


@app.get("/health")
def health_check():
    """Return service health."""
    return {"status": "ok"}


@app.post("/login")
async def login(username: str, password: str):
    """Authenticate user credentials."""
    return {"authenticated": auth.verify(username, password)}
''',
        encoding="utf-8",
    )

    services_dir = repo / "services"
    services_dir.mkdir()
    (services_dir / "__init__.py").write_text("", encoding="utf-8")
    (services_dir / "auth.py").write_text(
        '''"""Authentication service."""


class AuthService:
    """Simple authentication helper."""

    def __init__(self) -> None:
        self.secret_note = "demo"

    def verify(self, username: str, password: str) -> bool:
        """Verify username and password are present."""
        return bool(username and password)
''',
        encoding="utf-8",
    )

    # Deliberate suspicious pattern to confirm redaction (not a real credential!)
    (services_dir / "config_leak.py").write_text(
        'OPENAI_SAMPLE = "sk-test1234567890abcdefghijklmnop"\n'
        'PASSWORD = "SuperSecretDemoPassword99"\n',
        encoding="utf-8",
    )

    web_dir = repo / "web"
    web_dir.mkdir()
    (web_dir / "package.json").write_text(
        '{"name": "sample-web", "dependencies": {"express": "^4.19.0", "react": "^18.3.0"}}\n',
        encoding="utf-8",
    )
    (web_dir / "server.js").write_text(
        'const express = require("express");\n'
        'const app = express();\n'
        'app.get("/api/items", (req, res) => res.json([]));\n',
        encoding="utf-8",
    )

    # Ignored directories & files
    for ignored in (".git", "node_modules", "__pycache__", "dist", "build", "venv"):
        d = repo / ignored
        d.mkdir()
        (d / "ignore_me.py").write_text("print('should never be indexed')\n", encoding="utf-8")

    # Binary file & .env file
    (repo / "logo.png").write_bytes(b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR")
    (repo / "weird.py").write_bytes(b"def f():\x00return 1")
    (repo / ".env").write_text("OPENAI_API_KEY=sk-shouldneverberead123456789012345\n", encoding="utf-8")
    (repo / ".env.example").write_text("OPENAI_API_KEY=your_openai_api_key_here\n", encoding="utf-8")

    # Oversized file (> 100 KB limit in test_settings)
    (repo / "huge.py").write_text("#" * (120 * 1024), encoding="utf-8")

    return repo


class FakeEmbeddingClient:
    """Deterministic lightweight 384-dim normalized embedding client for unit/integration tests."""

    def __init__(self, dim: int = 384) -> None:
        self.dim = dim
        self.calls: List[List[str]] = []

    def _vec(self, text: str) -> List[float]:
        lowered = text.lower()
        buckets = [0.05] * self.dim
        keywords = [
            "auth", "login", "health", "fastapi", "express", "items", "config", "secret",
            "quotegate", "quote", "database", "router", "service", "model", "client", "test",
        ]
        for idx, kw in enumerate(keywords):
            buckets[idx] = float(lowered.count(kw)) + 0.05
        # Normalize to unit length like HuggingFace normalize_embeddings=True
        norm = sum(x * x for x in buckets) ** 0.5 or 1.0
        return [x / norm for x in buckets]

    def embed_documents(self, texts: List[str]) -> List[List[float]]:
        self.calls.append(list(texts))
        return [self._vec(t) for t in texts]

    def embed_query(self, text: str) -> List[float]:
        return self._vec(text)


class FakeChatResponse:
    def __init__(self, content: str) -> None:
        self.content = content


class FakeChatLLM:
    """Deterministic fake LangChain-compatible chat model (LCEL Runnable)."""

    def __init__(self, reply: str) -> None:
        self.reply = reply
        self.invocations = []

    def __call__(self, messages):
        self.invocations.append(messages)
        return FakeChatResponse(self.reply)

    def invoke(self, messages):
        return self(messages)


@pytest.fixture()
def fake_embeddings() -> FakeEmbeddingClient:
    return FakeEmbeddingClient()

"""FastAPI endpoint integration tests with mocked clone/AI backends."""

from __future__ import annotations

import shutil
from pathlib import Path
from unittest.mock import MagicMock

import httpx
import pytest

from backend.api.dependencies import get_pipeline
from backend.main import create_app
from backend.models.schemas import RepositoryMetadata
from backend.services.analysis_store import AnalysisStore
from backend.services.embedding_service import EmbeddingService
from backend.services.github_loader import GitHubRepositoryLoader
from backend.services.llm_engine import LLMAnalysisEngine
from backend.services.pipeline import RepoMindPipeline
from backend.services.rag_engine import RAGQuestionAnsweringEngine
from backend.services.report_generator import ReportGenerator
from backend.services.vector_store import LocalPersistentVectorClient, VectorStoreManager
from tests.conftest import FakeChatLLM


def _make_test_app(test_settings, sample_repo: Path, fake_embeddings):
    fake_loader = MagicMock()
    real_parser = GitHubRepositoryLoader(test_settings)
    fake_loader.parse_and_validate_url.side_effect = real_parser.parse_and_validate_url

    def _fake_load(repo_url: str, analysis_id: str, token=None):
        dest = test_settings.data_dir / f"clone_{analysis_id}"
        shutil.copytree(sample_repo, dest)
        meta = RepositoryMetadata(
            analysis_id=analysis_id,
            repo_url=repo_url,
            owner="owner",
            name="sample_repo",
            full_name="owner/sample_repo",
            default_branch="main",
        )
        return meta, dest

    fake_loader.load_repository.side_effect = _fake_load
    fake_loader.cleanup.side_effect = real_parser.cleanup

    emb_svc = EmbeddingService(settings=test_settings, client=fake_embeddings)
    vstore = VectorStoreManager(
        settings=test_settings,
        client=LocalPersistentVectorClient(test_settings.chroma_persist_dir),
    )
    fake_llm = FakeChatLLM('{"summary": "Mocked summary.", "overview": "Mocked arch.", "issues": []}')
    pipeline = RepoMindPipeline(
        settings=test_settings,
        github_loader=fake_loader,
        embedding_service=emb_svc,
        vector_store=vstore,
        llm_engine=LLMAnalysisEngine(settings=test_settings, llm=fake_llm),
        rag_engine=RAGQuestionAnsweringEngine(
            embedding_service=emb_svc, vector_store=vstore, settings=test_settings, llm=fake_llm
        ),
        report_generator=ReportGenerator(settings=test_settings),
        analysis_store=AnalysisStore(settings=test_settings),
    )

    app = create_app()
    app.dependency_overrides[get_pipeline] = lambda: pipeline
    return app


@pytest.mark.asyncio
async def test_api_end_to_end_flow(test_settings, sample_repo: Path, fake_embeddings):
    app = _make_test_app(test_settings, sample_repo, fake_embeddings)
    transport = httpx.ASGITransport(app=app)

    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        # Health & config status (Gemini + local HuggingFace embeddings)
        assert (await client.get("/health")).status_code == 200
        cfg_resp = await client.get("/api/v1/config/status")
        assert cfg_resp.status_code == 200
        cfg = cfg_resp.json()
        assert cfg["vector_backend"] == "local_numpy_fallback"
        assert cfg["embedding_provider"] == "huggingface"
        assert cfg["embedding_model"] == "sentence-transformers/all-MiniLM-L6-v2"
        assert cfg["embedding_dimension"] == 384
        assert "gemini_configured" in cfg
        assert "openai_configured" not in cfg

        # Invalid URL rejected with 400
        bad = await client.post("/api/v1/repositories/analyze", json={"repo_url": "https://gitlab.com/a/b"})
        assert bad.status_code == 400

        # Valid sync analysis
        res = await client.post(
            "/api/v1/repositories/analyze",
            json={
                "repo_url": "https://github.com/owner/sample_repo",
                "run_ai_analysis": True,
                "build_rag_index": True,
                "run_sync": True,
            },
        )
        assert res.status_code == 200
        body = res.json()
        aid = body["analysis_id"]
        assert body["status"] == "completed"

        # Status, full record, stats, files, file content
        assert (await client.get(f"/api/v1/repositories/{aid}/status")).status_code == 200
        assert (await client.get(f"/api/v1/repositories/{aid}")).status_code == 200
        stats = (await client.get(f"/api/v1/repositories/{aid}/stats")).json()
        assert stats["primary_language"] == "Python"
        assert stats["chunks_indexed"] > 0

        files_resp = await client.get(f"/api/v1/repositories/{aid}/files")
        assert "main.py" in files_resp.json()["files"]

        file_resp = await client.get(f"/api/v1/repositories/{aid}/file", params={"path": "services/auth.py"})
        assert file_resp.status_code == 200
        assert "AuthService" in file_resp.json()["content"]

        # Path traversal blocked
        assert (await client.get(f"/api/v1/repositories/{aid}/file", params={"path": "../../etc/passwd"})).status_code == 404

        # Explicit RAG re-index endpoint builds versioned index from saved sources.json
        idx_resp = await client.post(f"/api/v1/repositories/{aid}/index")
        assert idx_resp.status_code == 200
        idx_body = idx_resp.json()
        assert idx_body["rag_index_available"] is True
        assert idx_body["chunks_indexed"] > 0
        assert idx_body["embedding_dim"] == 384
        assert idx_body["embedding_model"] == "sentence-transformers/all-MiniLM-L6-v2"

        # RAG Chat
        chat_resp = await client.post(
            f"/api/v1/repositories/{aid}/chat",
            json={"question": "Where is authentication implemented?", "top_k": 3},
        )
        assert chat_resp.status_code == 200
        assert len(chat_resp.json()["sources"]) == 3

        # Documentation generation
        doc_resp = await client.post(
            f"/api/v1/repositories/{aid}/documentation",
            json={"doc_type": "readme_draft"},
        )
        assert doc_resp.status_code == 200
        assert doc_resp.json()["readme_draft"]

        # Report export (Markdown & JSON)
        md_rep = await client.get(f"/api/v1/repositories/{aid}/report", params={"format": "markdown"})
        assert md_rep.status_code == 200
        assert "RepoMind Analysis Report" in md_rep.text

        js_rep = await client.get(f"/api/v1/repositories/{aid}/report", params={"format": "json"})
        assert js_rep.status_code == 200
        assert js_rep.json()["analysis_id"] == aid

        # List & Delete
        assert len((await client.get("/api/v1/repositories")).json()) == 1
        assert (await client.delete(f"/api/v1/repositories/{aid}")).status_code == 200
        assert (await client.get(f"/api/v1/repositories/{aid}")).status_code == 404

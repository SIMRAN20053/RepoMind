"""Tests for RAGQuestionAnsweringEngine, LLMAnalysisEngine, and ReportGenerator."""

from __future__ import annotations

import json
from pathlib import Path

from backend.models.schemas import AnalysisRecord, AnalysisStatus, RepositoryMetadata
from backend.services.code_analyzer import CodeAnalyzer
from backend.services.code_chunker import CodeChunker
from backend.services.embedding_service import EmbeddingService
from backend.services.llm_engine import LLMAnalysisEngine
from backend.services.rag_engine import RAGQuestionAnsweringEngine
from backend.services.report_generator import ReportGenerator
from backend.services.repository_processor import RepositoryFileProcessor
from backend.services.vector_store import LocalPersistentVectorClient, VectorStoreManager
from tests.conftest import FakeChatLLM


def _build_record(test_settings, sample_repo: Path):
    processed = RepositoryFileProcessor(test_settings).process(sample_repo)
    analysis = CodeAnalyzer().analyze(processed)
    metadata = RepositoryMetadata(
        analysis_id="sample_001",
        repo_url="https://github.com/owner/sample_repo",
        owner="owner",
        name="sample_repo",
        full_name="owner/sample_repo",
    )
    record = AnalysisRecord(
        analysis_id="sample_001",
        status=AnalysisStatus.COMPLETED,
        progress_percent=100,
        current_step="Analysis complete",
        metadata=metadata,
        analysis=analysis,
        rag_index_available=True,
    )
    return record, processed.files


def test_rag_engine_returns_grounded_answer_with_sources(test_settings, sample_repo: Path, fake_embeddings):
    record, files = _build_record(test_settings, sample_repo)
    chunks = CodeChunker(test_settings).chunk_files(files, record.analysis_id, record.metadata.full_name)
    emb_svc = EmbeddingService(settings=test_settings, client=fake_embeddings)
    vectors = emb_svc.embed_texts([c.content for c in chunks])

    store = VectorStoreManager(
        settings=test_settings,
        client=LocalPersistentVectorClient(test_settings.chroma_persist_dir),
    )
    store.index_chunks(record.analysis_id, chunks, vectors)

    fake_llm = FakeChatLLM("Authentication is implemented in `services/auth.py` and invoked by `/login` in `main.py`.")
    rag = RAGQuestionAnsweringEngine(
        embedding_service=emb_svc,
        vector_store=store,
        settings=test_settings,
        llm=fake_llm,
    )

    resp = rag.answer_question(record, "Where is authentication implemented?", top_k=3)
    assert "services/auth.py" in resp.answer
    assert len(resp.sources) == 3
    assert resp.insufficient_evidence is False
    assert all(s.file_path for s in resp.sources)


def test_rag_engine_flags_insufficient_evidence(test_settings, sample_repo: Path, fake_embeddings):
    record, files = _build_record(test_settings, sample_repo)
    chunks = CodeChunker(test_settings).chunk_files(files, record.analysis_id, record.metadata.full_name)
    emb_svc = EmbeddingService(settings=test_settings, client=fake_embeddings)
    vectors = emb_svc.embed_texts([c.content for c in chunks])

    store = VectorStoreManager(
        settings=test_settings,
        client=LocalPersistentVectorClient(test_settings.chroma_persist_dir),
    )
    store.index_chunks(record.analysis_id, chunks, vectors)

    fake_llm = FakeChatLLM("There is insufficient context in the retrieved files to determine payment processing.")
    rag = RAGQuestionAnsweringEngine(
        embedding_service=emb_svc,
        vector_store=store,
        settings=test_settings,
        llm=fake_llm,
    )
    resp = rag.answer_question(record, "How does Stripe billing work?")
    assert resp.insufficient_evidence is True


def test_llm_engine_and_report_generator(test_settings, sample_repo: Path):
    record, files = _build_record(test_settings, sample_repo)

    overview_json = json.dumps(
        {
            "summary": "FastAPI sample service with auth helper.",
            "purpose": "Testing RepoMind analysis pipeline.",
            "readme_summary": "Describes the sample FastAPI service.",
            "key_components": ["main.py: FastAPI app"],
            "verified_facts": ["Has /health endpoint"],
            "assumptions_and_gaps": ["No database layer detected"],
            "recommendations": ["Move secrets out of code"],
        }
    )
    llm_overview = FakeChatLLM(overview_json)
    engine = LLMAnalysisEngine(settings=test_settings, llm=llm_overview)
    record.overview = engine.generate_overview(record.metadata, record.analysis, files)
    assert "FastAPI sample service" in record.overview.summary

    review_json = json.dumps({"summary": "Preliminary review complete.", "issues": []})
    review_engine = LLMAnalysisEngine(settings=test_settings, llm=FakeChatLLM(review_json))
    record.code_review = review_engine.generate_code_review(record.metadata, record.analysis, files)
    # Deterministic secret pattern findings must still appear redacted
    assert any("credential" in i.title.lower() for i in record.code_review.issues)

    gen = ReportGenerator(settings=test_settings)
    md_path = gen.export_markdown(record)
    json_path = gen.export_json(record)
    assert md_path.is_file()
    assert json_path.is_file()
    md_text = md_path.read_text(encoding="utf-8")
    assert "owner/sample_repo" in md_text
    assert "sk-test1234567890abcdefghijklmnop" not in md_text

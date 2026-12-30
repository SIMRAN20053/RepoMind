"""End-to-end orchestration pipeline for repository ingestion, analysis, and RAG indexing."""

from __future__ import annotations

import logging
import time
import uuid
from pathlib import Path
from typing import List, Optional

from backend.core.config import Settings, get_settings
from backend.core.exceptions import (
    AnalysisNotFoundError,
    ConfigurationError,
    EmbeddingServiceError,
    LLMServiceError,
    RepoMindError,
)
from backend.models.schemas import (
    AnalysisRecord,
    AnalysisStatus,
    RepositoryMetadata,
    SourceFile,
)
from backend.services.analysis_store import AnalysisStore
from backend.services.code_analyzer import CodeAnalyzer
from backend.services.code_chunker import CodeChunker
from backend.services.embedding_service import EmbeddingService
from backend.services.gemini_service import GeminiLLMService
from backend.services.github_loader import GitHubRepositoryLoader
from backend.services.llm_engine import LLMAnalysisEngine
from backend.services.rag_engine import RAGQuestionAnsweringEngine
from backend.services.report_generator import ReportGenerator
from backend.services.repository_processor import RepositoryFileProcessor
from backend.services.vector_store import VectorStoreManager

logger = logging.getLogger(__name__)


class RepoMindPipeline:
    """Coordinates all RepoMind services with dependency injection."""

    def __init__(
        self,
        settings: Optional[Settings] = None,
        github_loader: Optional[GitHubRepositoryLoader] = None,
        file_processor: Optional[RepositoryFileProcessor] = None,
        code_analyzer: Optional[CodeAnalyzer] = None,
        code_chunker: Optional[CodeChunker] = None,
        embedding_service: Optional[EmbeddingService] = None,
        vector_store: Optional[VectorStoreManager] = None,
        gemini_service: Optional[GeminiLLMService] = None,
        llm_engine: Optional[LLMAnalysisEngine] = None,
        rag_engine: Optional[RAGQuestionAnsweringEngine] = None,
        report_generator: Optional[ReportGenerator] = None,
        analysis_store: Optional[AnalysisStore] = None,
    ) -> None:
        self.settings = settings or get_settings()
        self.github_loader = github_loader or GitHubRepositoryLoader(self.settings)
        self.file_processor = file_processor or RepositoryFileProcessor(self.settings)
        self.code_analyzer = code_analyzer or CodeAnalyzer()
        self.code_chunker = code_chunker or CodeChunker(self.settings)
        self.embedding_service = embedding_service or EmbeddingService(self.settings)
        self.vector_store = vector_store or VectorStoreManager(self.settings)
        self.gemini_service = gemini_service or GeminiLLMService(self.settings)
        self.llm_engine = llm_engine or LLMAnalysisEngine(
            settings=self.settings,
            gemini_service=self.gemini_service,
        )
        self.rag_engine = rag_engine or RAGQuestionAnsweringEngine(
            embedding_service=self.embedding_service,
            vector_store=self.vector_store,
            settings=self.settings,
            gemini_service=self.gemini_service,
        )
        self.report_generator = report_generator or ReportGenerator(self.settings)
        self.analysis_store = analysis_store or AnalysisStore(self.settings)

    def create_analysis_record(self, repo_url: str) -> AnalysisRecord:
        """Validate URL immediately and persist an initial PENDING record."""
        parsed = self.github_loader.parse_and_validate_url(repo_url)
        analysis_id = f"{parsed.owner}_{parsed.repo}_{uuid.uuid4().hex[:8]}"
        metadata = RepositoryMetadata(
            analysis_id=analysis_id,
            repo_url=parsed.canonical_url,
            owner=parsed.owner,
            name=parsed.repo,
            full_name=parsed.full_name,
        )
        record = AnalysisRecord(
            analysis_id=analysis_id,
            status=AnalysisStatus.PENDING,
            progress_percent=5,
            current_step="Queued for analysis",
            metadata=metadata,
        )
        self.analysis_store.save(record)
        return record

    def _update_progress(
        self,
        record: AnalysisRecord,
        status: AnalysisStatus,
        percent: int,
        step: str,
    ) -> None:
        record.status = status
        record.progress_percent = percent
        record.current_step = step
        self.analysis_store.save(record)

    def _build_index_from_files(
        self,
        record: AnalysisRecord,
        files: List[SourceFile],
    ) -> int:
        chunks = self.code_chunker.chunk_files(
            files=files,
            repository_id=record.analysis_id,
            repository_name=record.metadata.full_name,
        )
        if not chunks:
            record.analysis.stats.chunks_indexed = 0
            record.rag_index_available = False
            return 0

        texts = [
            f"File: {c.file_path} ({c.language}, lines {c.start_line}-{c.end_line})\n{c.content}"
            for c in chunks
        ]
        vectors = self.embedding_service.embed_texts(texts)
        dim = len(vectors[0]) if vectors and vectors[0] else self.embedding_service.dimension
        indexed = self.vector_store.index_chunks(
            repository_id=record.analysis_id,
            chunks=chunks,
            embeddings=vectors,
            embedding_model=self.embedding_service.model_name,
            embedding_dim=dim,
        )
        record.analysis.stats.chunks_indexed = indexed
        record.rag_index_available = indexed > 0
        record.embedding_model = self.embedding_service.model_name
        record.embedding_dim = dim
        return indexed

    def index_repository(self, analysis_id: str) -> AnalysisRecord:
        """Build or rebuild the versioned RAG vector index from saved `sources.json`."""
        record = self.analysis_store.get(analysis_id)
        if record is None:
            raise AnalysisNotFoundError(f"Analysis '{analysis_id}' was not found.")

        files = self.analysis_store.load_sources(analysis_id)
        if not files:
            raise RepoMindError(
                f"Stored source files for '{analysis_id}' are unavailable. Re-analyze the repository.",
                status_code=404,
            )

        self._build_index_from_files(record, files)
        # Clear obsolete OpenAI/indexing warnings once index succeeds
        record.warnings = [
            w for w in record.warnings
            if "rag vector indexing" not in w.lower() and "openai" not in w.lower()
        ]
        self.analysis_store.save(record)
        return record

    def run_analysis(
        self,
        analysis_id: str,
        repo_url: str,
        github_token: Optional[str] = None,
        run_ai_analysis: bool = True,
        build_rag_index: bool = True,
    ) -> AnalysisRecord:
        """Execute full repository ingestion, static analysis, local RAG indexing, and Gemini insights."""
        start_time = time.perf_counter()
        record = self.analysis_store.get(analysis_id)
        if record is None:
            record = self.create_analysis_record(repo_url)

        clone_path: Optional[Path] = None
        try:
            # 1. Clone & fetch metadata
            self._update_progress(record, AnalysisStatus.CLONING, 15, "Fetching GitHub metadata & cloning repository...")
            metadata, clone_path = self.github_loader.load_repository(
                repo_url=repo_url,
                analysis_id=record.analysis_id,
                token=github_token,
            )
            record.metadata = metadata

            # 2. Extract & filter files
            self._update_progress(record, AnalysisStatus.EXTRACTING, 35, "Extracting and filtering source files...")
            processed = self.file_processor.process(clone_path)
            if not processed.files:
                record.warnings.append("No supported source files remained after filtering.")
            self.analysis_store.save_sources(record.analysis_id, processed.files)

            # 3. Deterministic code & AST analysis
            self._update_progress(record, AnalysisStatus.ANALYZING, 50, "Analyzing code structure, AST symbols, and dependencies...")
            analysis_result = self.code_analyzer.analyze(processed)
            record.analysis = analysis_result

            # 4. Chunking, Local Embeddings, Versioned Vector Store Indexing
            if build_rag_index and processed.files:
                self._update_progress(record, AnalysisStatus.INDEXING, 65, "Chunking code and building local ChromaDB vector index...")
                try:
                    self._build_index_from_files(record, processed.files)
                except (ConfigurationError, EmbeddingServiceError, RepoMindError) as exc:
                    logger.warning("RAG indexing skipped for %s: %s", record.analysis_id, exc.message)
                    record.warnings.append(f"RAG vector indexing unavailable: {exc.message}")

            # 5. Gemini LLM insights (overview, architecture, preliminary code review)
            if run_ai_analysis and processed.files:
                self._update_progress(record, AnalysisStatus.GENERATING_INSIGHTS, 82, "Generating Gemini overview, architecture, and code review...")
                try:
                    record.overview = self.llm_engine.generate_overview(
                        record.metadata, record.analysis, processed.files
                    )
                    record.architecture = self.llm_engine.generate_architecture(
                        record.metadata, record.analysis, processed.files
                    )
                    record.code_review = self.llm_engine.generate_code_review(
                        record.metadata, record.analysis, processed.files
                    )
                    record.ai_insights_available = True
                except (ConfigurationError, LLMServiceError, RepoMindError) as exc:
                    logger.warning("AI insights skipped for %s: %s", record.analysis_id, exc.message)
                    record.warnings.append(f"AI insights unavailable: {exc.message}")

            # 6. Finalize & export initial reports
            record.analysis.stats.analysis_duration_seconds = round(time.perf_counter() - start_time, 2)
            self._update_progress(record, AnalysisStatus.COMPLETED, 100, "Analysis complete")
            try:
                self.report_generator.export_markdown(record)
                self.report_generator.export_json(record)
            except Exception as exc:
                logger.warning("Report export failed for %s: %s", record.analysis_id, exc)

            return record

        except RepoMindError as exc:
            logger.error("Pipeline error for %s: %s", analysis_id, exc.message)
            record.status = AnalysisStatus.FAILED
            record.error_message = exc.message
            record.current_step = "Failed"
            record.analysis.stats.analysis_duration_seconds = round(time.perf_counter() - start_time, 2)
            self.analysis_store.save(record)
            return record
        except Exception as exc:
            logger.exception("Unexpected pipeline error for %s", analysis_id)
            record.status = AnalysisStatus.FAILED
            record.error_message = f"Unexpected error during analysis: {exc}"
            record.current_step = "Failed"
            record.analysis.stats.analysis_duration_seconds = round(time.perf_counter() - start_time, 2)
            self.analysis_store.save(record)
            return record
        finally:
            if clone_path and not self.settings.keep_cloned_repos:
                self.github_loader.cleanup(clone_path)

    def delete_analysis(self, analysis_id: str) -> bool:
        """Remove persisted analysis record, sources, and all vector collections."""
        self.vector_store.delete_collection(analysis_id)
        return self.analysis_store.delete(analysis_id)

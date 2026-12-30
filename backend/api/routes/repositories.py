"""Repository analysis, documentation, RAG chat, and report endpoints."""

from __future__ import annotations

import logging
from typing import List, Literal

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query
from fastapi.responses import PlainTextResponse, Response

from backend.api.dependencies import get_pipeline
from backend.core.exceptions import AnalysisNotFoundError, RepoMindError
from backend.models.schemas import (
    AnalysisRecord,
    AnalysisStatus,
    AnalysisStatusResponse,
    AnalysisSummaryItem,
    AnalyzeRepositoryRequest,
    AnalyzeRepositoryResponse,
    ChatRequest,
    ChatResponse,
    DocumentationBundle,
    GenerateDocsRequest,
    IndexRepositoryResponse,
    RepositoryStats,
)
from backend.services.pipeline import RepoMindPipeline

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/v1/repositories", tags=["Repositories"])


def _require_record(pipeline: RepoMindPipeline, analysis_id: str) -> AnalysisRecord:
    record = pipeline.analysis_store.get(analysis_id)
    if record is None:
        raise AnalysisNotFoundError(f"Analysis '{analysis_id}' was not found.")
    return record


@router.post("/analyze", response_model=AnalyzeRepositoryResponse)
def analyze_repository(
    request: AnalyzeRepositoryRequest,
    background_tasks: BackgroundTasks,
    pipeline: RepoMindPipeline = Depends(get_pipeline),
) -> AnalyzeRepositoryResponse:
    # Validate URL synchronously so invalid URLs fail fast with 400
    record = pipeline.create_analysis_record(request.repo_url)

    if request.run_sync:
        completed = pipeline.run_analysis(
            analysis_id=record.analysis_id,
            repo_url=request.repo_url,
            github_token=request.github_token,
            run_ai_analysis=request.run_ai_analysis,
            build_rag_index=request.build_rag_index,
        )
        return AnalyzeRepositoryResponse(
            analysis_id=completed.analysis_id,
            status=completed.status,
            message=completed.error_message or completed.current_step,
        )

    background_tasks.add_task(
        pipeline.run_analysis,
        analysis_id=record.analysis_id,
        repo_url=request.repo_url,
        github_token=request.github_token,
        run_ai_analysis=request.run_ai_analysis,
        build_rag_index=request.build_rag_index,
    )
    return AnalyzeRepositoryResponse(
        analysis_id=record.analysis_id,
        status=record.status,
        message="Repository analysis started.",
    )


@router.get("", response_model=List[AnalysisSummaryItem])
def list_analyses(
    pipeline: RepoMindPipeline = Depends(get_pipeline),
) -> List[AnalysisSummaryItem]:
    return pipeline.analysis_store.list_summaries()


@router.get("/{analysis_id}/status", response_model=AnalysisStatusResponse)
def get_analysis_status(
    analysis_id: str,
    pipeline: RepoMindPipeline = Depends(get_pipeline),
) -> AnalysisStatusResponse:
    record = _require_record(pipeline, analysis_id)
    return AnalysisStatusResponse(
        analysis_id=record.analysis_id,
        status=record.status,
        progress_percent=record.progress_percent,
        current_step=record.current_step,
        error_message=record.error_message,
        repo_name=record.metadata.full_name,
        repo_url=record.metadata.repo_url,
        ai_insights_available=record.ai_insights_available,
        rag_index_available=record.rag_index_available,
        embedding_model=record.embedding_model,
        embedding_dim=record.embedding_dim,
        warnings=record.warnings,
    )


@router.get("/{analysis_id}", response_model=AnalysisRecord)
def get_analysis(
    analysis_id: str,
    pipeline: RepoMindPipeline = Depends(get_pipeline),
) -> AnalysisRecord:
    return _require_record(pipeline, analysis_id)


@router.get("/{analysis_id}/stats", response_model=RepositoryStats)
def get_analysis_stats(
    analysis_id: str,
    pipeline: RepoMindPipeline = Depends(get_pipeline),
) -> RepositoryStats:
    record = _require_record(pipeline, analysis_id)
    return record.analysis.stats


@router.get("/{analysis_id}/files")
def list_repository_files(
    analysis_id: str,
    pipeline: RepoMindPipeline = Depends(get_pipeline),
) -> dict:
    record = _require_record(pipeline, analysis_id)
    return {
        "analysis_id": record.analysis_id,
        "directory_tree": record.analysis.directory_tree,
        "files": record.analysis.file_paths,
        "entry_points": record.analysis.entry_points,
        "config_files": record.analysis.config_files,
    }


@router.get("/{analysis_id}/file")
def get_repository_file_content(
    analysis_id: str,
    path: str = Query(..., min_length=1, description="Relative POSIX path inside repository"),
    pipeline: RepoMindPipeline = Depends(get_pipeline),
) -> dict:
    _require_record(pipeline, analysis_id)
    sf = pipeline.analysis_store.get_source_file(analysis_id, path)
    if sf is None:
        raise HTTPException(status_code=404, detail=f"File '{path}' not found in analyzed snapshot.")
    return sf.model_dump()


@router.post("/{analysis_id}/documentation", response_model=DocumentationBundle)
def generate_documentation(
    analysis_id: str,
    request: GenerateDocsRequest,
    pipeline: RepoMindPipeline = Depends(get_pipeline),
) -> DocumentationBundle:
    record = _require_record(pipeline, analysis_id)
    if record.status != AnalysisStatus.COMPLETED:
        raise HTTPException(
            status_code=409,
            detail=f"Analysis is not complete (current status: {record.status.value}).",
        )
    files = pipeline.analysis_store.load_sources(analysis_id)
    if not files:
        raise HTTPException(
            status_code=404,
            detail="Stored source files for this analysis are unavailable.",
        )

    bundle = pipeline.llm_engine.generate_documentation(
        metadata=record.metadata,
        analysis=record.analysis,
        files=files,
        doc_type=request.doc_type,
    )

    if record.documentation is None:
        record.documentation = bundle
    else:
        for field in (
            "readme_draft",
            "architecture_doc",
            "module_explanations",
            "api_documentation",
            "onboarding_guide",
        ):
            new_val = getattr(bundle, field)
            if new_val:
                setattr(record.documentation, field, new_val)
        record.documentation.generated_at = bundle.generated_at

    pipeline.analysis_store.save(record)
    return record.documentation


@router.post("/{analysis_id}/index", response_model=IndexRepositoryResponse)
def build_repository_index(
    analysis_id: str,
    pipeline: RepoMindPipeline = Depends(get_pipeline),
) -> IndexRepositoryResponse:
    """Build or rebuild the versioned local-embedding vector index from saved source snapshots."""
    record = pipeline.index_repository(analysis_id)
    chunks = record.analysis.stats.chunks_indexed
    return IndexRepositoryResponse(
        analysis_id=record.analysis_id,
        chunks_indexed=chunks,
        rag_index_available=record.rag_index_available,
        embedding_model=record.embedding_model or pipeline.embedding_service.model_name,
        embedding_dim=record.embedding_dim or pipeline.embedding_service.dimension,
        vector_backend=pipeline.vector_store.backend_name,
        message=(
            f"Indexed {chunks} chunks using {record.embedding_model} "
            f"({record.embedding_dim}-dim, {pipeline.vector_store.backend_name})."
        ),
    )


@router.post("/{analysis_id}/chat", response_model=ChatResponse)
def chat_with_repository(
    analysis_id: str,
    request: ChatRequest,
    pipeline: RepoMindPipeline = Depends(get_pipeline),
) -> ChatResponse:
    record = _require_record(pipeline, analysis_id)
    if not record.rag_index_available:
        raise HTTPException(
            status_code=409,
            detail=(
                "No vector index is available for this repository. "
                "Click 'Build RAG Vector Index' to index it using local Sentence Transformers embeddings."
            ),
        )
    try:
        return pipeline.rag_engine.answer_question(
            record=record,
            question=request.question,
            top_k=request.top_k,
            chat_history=request.chat_history,
        )
    except RepoMindError:
        raise


@router.get("/{analysis_id}/report")
def get_analysis_report(
    analysis_id: str,
    format: Literal["markdown", "json"] = Query(default="markdown"),
    pipeline: RepoMindPipeline = Depends(get_pipeline),
) -> Response:
    record = _require_record(pipeline, analysis_id)
    if format == "json":
        content = pipeline.report_generator.render_json(record)
        return Response(
            content=content,
            media_type="application/json",
            headers={
                "Content-Disposition": f'attachment; filename="{record.metadata.name}_report.json"'
            },
        )
    content = pipeline.report_generator.render_markdown(record)
    return PlainTextResponse(
        content=content,
        media_type="text/markdown; charset=utf-8",
        headers={
            "Content-Disposition": f'attachment; filename="{record.metadata.name}_report.md"'
        },
    )


@router.delete("/{analysis_id}")
def delete_analysis(
    analysis_id: str,
    pipeline: RepoMindPipeline = Depends(get_pipeline),
) -> dict:
    removed = pipeline.delete_analysis(analysis_id)
    if not removed:
        raise HTTPException(status_code=404, detail=f"Analysis '{analysis_id}' not found.")
    return {"deleted": True, "analysis_id": analysis_id}

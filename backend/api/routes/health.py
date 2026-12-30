"""Health and configuration status endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Depends

from backend.api.dependencies import get_app_settings, get_pipeline
from backend.core.config import Settings
from backend.models.schemas import ConfigStatusResponse
from backend.services.pipeline import RepoMindPipeline

router = APIRouter(tags=["System"])


@router.get("/health")
def health_check() -> dict[str, str]:
    return {"status": "ok", "service": "repomind-api"}


@router.get("/api/v1/config/status", response_model=ConfigStatusResponse)
def config_status(
    settings: Settings = Depends(get_app_settings),
    pipeline: RepoMindPipeline = Depends(get_pipeline),
) -> ConfigStatusResponse:
    return ConfigStatusResponse(
        app_name=settings.app_name,
        version=settings.app_version,
        gemini_configured=settings.gemini_configured,
        chat_model=settings.gemini_model,
        embedding_provider=pipeline.embedding_service.provider,
        embedding_model=pipeline.embedding_service.model_name,
        embedding_device=pipeline.embedding_service.device,
        embedding_dimension=pipeline.embedding_service.dimension,
        vector_backend=pipeline.vector_store.backend_name,
        github_token_configured=bool(settings.github_token),
        rag_top_k=settings.rag_top_k,
        max_file_size_kb=settings.max_file_size_kb,
        max_files_analyzed=settings.max_files_analyzed,
    )

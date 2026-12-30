"""FastAPI dependency injection providers."""

from __future__ import annotations

from functools import lru_cache

from backend.core.config import Settings, get_settings
from backend.services.pipeline import RepoMindPipeline


@lru_cache(maxsize=1)
def get_pipeline() -> RepoMindPipeline:
    """Return singleton RepoMindPipeline instance for the backend process."""
    return RepoMindPipeline(settings=get_settings())


def get_app_settings() -> Settings:
    return get_settings()

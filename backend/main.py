"""FastAPI application entrypoint for RepoMind."""

from __future__ import annotations

import logging
from contextlib import asynccontextmanager
from typing import AsyncGenerator

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from backend.api.routes import health, repositories
from backend.core.config import get_settings
from backend.core.exceptions import RepoMindError
from backend.core.logging_config import setup_logging

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None, None]:
    settings = get_settings()
    setup_logging(settings.log_level)
    settings.ensure_directories()
    logger.info(
        "Starting %s v%s (Gemini configured: %s, chat model: %s, embedding model: %s on %s)",
        settings.app_name,
        settings.app_version,
        settings.gemini_configured,
        settings.gemini_model,
        settings.embedding_model,
        settings.embedding_device,
    )
    yield
    logger.info("Shutting down %s", settings.app_name)


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(
        title="RepoMind – GenAI GitHub Repository Analyzer API",
        description="Analyze GitHub repositories using AST inspection, LangChain, Google Gemini, local Sentence Transformers, and ChromaDB RAG.",
        version=settings.app_version,
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.exception_handler(RepoMindError)
    async def handle_repomind_error(_: Request, exc: RepoMindError) -> JSONResponse:
        return JSONResponse(
            status_code=exc.status_code,
            content={"detail": exc.message, "error_type": exc.__class__.__name__},
        )

    app.include_router(health.router)
    app.include_router(repositories.router)
    return app


app = create_app()


if __name__ == "__main__":
    import uvicorn

    cfg = get_settings()
    uvicorn.run(
        "backend.main:app",
        host=cfg.backend_host,
        port=cfg.backend_port,
        reload=False,
    )

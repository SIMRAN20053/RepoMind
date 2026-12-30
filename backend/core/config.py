"""Application configuration powered by Pydantic Settings."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import List

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Runtime configuration loaded from environment variables and `.env`."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    # Application
    app_name: str = "RepoMind"
    app_version: str = "2.0.0"
    log_level: str = "INFO"

    # Google Gemini LLM Configuration
    gemini_api_key: str = Field(default="", description="Google Gemini API key")
    gemini_model: str = "gemini-3.5-flash-lite"
    gemini_temperature: float = Field(default=0.1, ge=0.0, le=2.0)
    gemini_request_timeout: int = Field(default=60, ge=5, le=300)

    # Local Hugging Face Embeddings Configuration
    embedding_provider: str = "huggingface"
    embedding_model: str = "sentence-transformers/all-MiniLM-L6-v2"
    embedding_device: str = "cpu"
    embedding_batch_size: int = Field(default=32, ge=1, le=256)

    # GitHub Configuration
    github_token: str = Field(default="", description="Optional default GitHub PAT")
    github_api_base: str = "https://api.github.com"

    # Repository Ingestion Limits
    max_repo_size_mb: int = Field(default=200, ge=1, le=2000)
    max_file_size_kb: int = Field(default=512, ge=10, le=5120)
    max_files_analyzed: int = Field(default=500, ge=10, le=5000)
    clone_timeout_seconds: int = Field(default=120, ge=10, le=600)
    keep_cloned_repos: bool = False

    # Chunking & RAG Configuration
    chunk_size: int = Field(default=1500, ge=200, le=8000)
    chunk_overlap: int = Field(default=200, ge=0, le=2000)
    max_chunk_tokens: int = Field(default=600, ge=100, le=4000)
    rag_top_k: int = Field(default=8, ge=1, le=30)

    # Storage Paths
    data_dir: Path = Path("data")
    chroma_persist_dir: Path = Path("data/chroma")
    reports_dir: Path = Path("reports")
    embedding_cache_path: Path = Path("data/embedding_cache.json")
    analyses_store_path: Path = Path("data/analyses")
    prompts_dir: Path = Path(__file__).resolve().parent.parent / "prompts"

    # Server Settings
    backend_host: str = "127.0.0.1"
    backend_port: int = 8000
    cors_origins: str = "http://localhost:8501,http://127.0.0.1:8501,http://localhost:5173,http://127.0.0.1:5173"

    @field_validator("gemini_api_key", "github_token", mode="before")
    @classmethod
    def _strip_placeholder(cls, value: object) -> str:
        if value is None:
            return ""
        text = str(value).strip()
        if text in {"your_gemini_api_key_here", "your_github_token_here"}:
            return ""
        return text

    @property
    def cors_origin_list(self) -> List[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    @property
    def gemini_configured(self) -> bool:
        return bool(self.gemini_api_key)

    @property
    def max_file_size_bytes(self) -> int:
        return self.max_file_size_kb * 1024

    def ensure_directories(self) -> None:
        """Create required runtime directories if they do not exist."""
        self.data_dir.mkdir(parents=True, exist_ok=True)
        self.chroma_persist_dir.mkdir(parents=True, exist_ok=True)
        self.reports_dir.mkdir(parents=True, exist_ok=True)
        self.analyses_store_path.mkdir(parents=True, exist_ok=True)
        self.embedding_cache_path.parent.mkdir(parents=True, exist_ok=True)


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return cached Settings instance."""
    settings = Settings()
    settings.ensure_directories()
    return settings

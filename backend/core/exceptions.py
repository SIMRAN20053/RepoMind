"""Domain-specific exceptions for RepoMind."""

from __future__ import annotations


class RepoMindError(Exception):
    """Base exception for all RepoMind domain errors."""

    def __init__(self, message: str, status_code: int = 500) -> None:
        super().__init__(message)
        self.message = message
        self.status_code = status_code


class InvalidRepositoryURLError(RepoMindError):
    """Raised when the supplied GitHub repository URL is invalid."""

    def __init__(self, message: str) -> None:
        super().__init__(message, status_code=400)


class RepositoryAccessError(RepoMindError):
    """Raised when a repository cannot be found, accessed, or cloned."""

    def __init__(self, message: str, status_code: int = 404) -> None:
        super().__init__(message, status_code=status_code)


class RepositorySizeLimitError(RepoMindError):
    """Raised when a repository exceeds configured size or safety limits."""

    def __init__(self, message: str) -> None:
        super().__init__(message, status_code=413)


class AnalysisNotFoundError(RepoMindError):
    """Raised when a requested repository analysis ID does not exist."""

    def __init__(self, message: str) -> None:
        super().__init__(message, status_code=404)


class ConfigurationError(RepoMindError):
    """Raised when a required external configuration (e.g. API key) is missing."""

    def __init__(self, message: str) -> None:
        super().__init__(message, status_code=503)


class EmbeddingServiceError(RepoMindError):
    """Raised when generating embeddings fails."""

    def __init__(self, message: str, status_code: int = 502) -> None:
        super().__init__(message, status_code=status_code)


class VectorStoreError(RepoMindError):
    """Raised on ChromaDB storage or retrieval failures."""

    def __init__(self, message: str, status_code: int = 500) -> None:
        super().__init__(message, status_code=status_code)


class LLMServiceError(RepoMindError):
    """Raised when an LLM analysis or RAG request fails."""

    def __init__(self, message: str, status_code: int = 502) -> None:
        super().__init__(message, status_code=status_code)

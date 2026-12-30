"""Reusable Google Gemini LLM service powered by LangChain `ChatGoogleGenerativeAI`."""

from __future__ import annotations

import logging
import threading
from typing import Any, Optional, Protocol

from backend.core.config import Settings, get_settings
from backend.core.exceptions import ConfigurationError, LLMServiceError

logger = logging.getLogger(__name__)


class ChatModelProtocol(Protocol):
    def invoke(self, messages: Any) -> Any: ...


class GeminiLLMService:
    """Manages reusable, lazily initialized `ChatGoogleGenerativeAI` instances."""

    def __init__(
        self,
        settings: Optional[Settings] = None,
        client: Optional[ChatModelProtocol] = None,
    ) -> None:
        self._settings = settings or get_settings()
        self._client = client
        self._lock = threading.Lock()

    @property
    def model_name(self) -> str:
        return self._settings.gemini_model

    @property
    def is_configured(self) -> bool:
        return self._client is not None or self._settings.gemini_configured

    def get_llm(self) -> ChatModelProtocol:
        """Return a cached ChatGoogleGenerativeAI instance, initializing it once on demand."""
        if self._client is not None:
            return self._client

        with self._lock:
            if self._client is not None:
                return self._client

            if not self._settings.gemini_configured:
                raise ConfigurationError(
                    "GEMINI_API_KEY is not configured. Add it to .env to run Gemini AI features."
                )

            try:
                from langchain_google_genai import ChatGoogleGenerativeAI
            except (ImportError, OSError) as exc:
                raise ConfigurationError(
                    f"langchain-google-genai is unavailable: {exc}. Run 'uv sync'."
                ) from exc

            try:
                self._client = ChatGoogleGenerativeAI(
                    model=self._settings.gemini_model,
                    google_api_key=self._settings.gemini_api_key,
                    temperature=self._settings.gemini_temperature,
                    timeout=self._settings.gemini_request_timeout,
                    max_retries=2,
                )
                logger.info(
                    "Initialized Gemini LLM client (model=%s, temperature=%s)",
                    self._settings.gemini_model,
                    self._settings.gemini_temperature,
                )
                return self._client
            except Exception as exc:
                raise LLMServiceError(f"Failed to initialize Gemini LLM: {exc}") from exc

    @staticmethod
    def map_error(context_label: str, exc: Exception) -> LLMServiceError:
        """Translate provider exceptions into clear, user-actionable LLMServiceError messages."""
        msg = str(exc)
        lowered = msg.lower()
        if "resourceexhausted" in lowered or "quota" in lowered or "429" in lowered or "rate limit" in lowered:
            return LLMServiceError(
                f"Gemini API quota or rate limit exceeded ({context_label}). "
                "Wait a moment and retry, or check your Google AI Studio quota.",
                status_code=429,
            )
        if "api_key" in lowered or "api key" in lowered or "unauthenticated" in lowered or "401" in lowered or "403" in lowered:
            return LLMServiceError(
                f"Gemini API authentication failed ({context_label}). "
                "Verify GEMINI_API_KEY in .env has access to the configured model.",
                status_code=401,
            )
        if "not found" in lowered and "model" in lowered:
            return LLMServiceError(
                f"Configured Gemini model is unavailable ({context_label}). "
                "Verify GEMINI_MODEL in .env (default: gemini-3.5-flash-lite).",
                status_code=400,
            )
        return LLMServiceError(f"Gemini LLM generation failed ({context_label}): {msg}")

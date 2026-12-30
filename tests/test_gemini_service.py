"""Tests for GeminiLLMService initialization, missing key handling, and error mapping."""

from __future__ import annotations

from unittest.mock import MagicMock, patch

import pytest

from backend.core.exceptions import ConfigurationError, LLMServiceError
from backend.services.gemini_service import GeminiLLMService


def test_gemini_missing_key_raises_config_error(test_settings):
    svc = GeminiLLMService(settings=test_settings)
    assert svc.is_configured is False
    with pytest.raises(ConfigurationError) as exc_info:
        svc.get_llm()
    assert "GEMINI_API_KEY" in exc_info.value.message


def test_gemini_initializes_once_and_reuses_client(test_settings):
    settings = test_settings.model_copy(
        update={
            "gemini_api_key": "fake-gemini-key-for-unit-test",
            "gemini_model": "gemini-3.5-flash-lite",
            "gemini_temperature": 0.2,
            "gemini_request_timeout": 45,
        }
    )
    fake_instance = MagicMock()
    with patch("langchain_google_genai.ChatGoogleGenerativeAI", return_value=fake_instance) as mock_cls:
        svc = GeminiLLMService(settings=settings)
        first = svc.get_llm()
        second = svc.get_llm()
        assert first is fake_instance
        assert second is fake_instance
        mock_cls.assert_called_once_with(
            model="gemini-3.5-flash-lite",
            google_api_key="fake-gemini-key-for-unit-test",
            temperature=0.2,
            timeout=45,
            max_retries=2,
        )


def test_gemini_error_mapping():
    quota_err = GeminiLLMService.map_error("rag_assistant", RuntimeError("429 ResourceExhausted quota exceeded"))
    assert isinstance(quota_err, LLMServiceError)
    assert quota_err.status_code == 429
    assert "quota" in quota_err.message.lower()

    auth_err = GeminiLLMService.map_error("overview", RuntimeError("401 invalid API key"))
    assert auth_err.status_code == 401

    model_err = GeminiLLMService.map_error("arch", RuntimeError("Model not found: bad-model"))
    assert model_err.status_code == 400

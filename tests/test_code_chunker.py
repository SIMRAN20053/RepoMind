"""Tests for CodeChunker AST splitting, line numbers, and metadata preservation."""

from __future__ import annotations

from pathlib import Path

from backend.services.code_chunker import CodeChunker
from backend.services.repository_processor import RepositoryFileProcessor


def test_chunker_preserves_metadata_and_line_numbers(test_settings, sample_repo: Path):
    processed = RepositoryFileProcessor(test_settings).process(sample_repo)
    chunker = CodeChunker(test_settings)
    chunks = chunker.chunk_files(
        processed.files,
        repository_id="test_repo_01",
        repository_name="owner/sample_repo",
    )

    assert len(chunks) > 0
    for c in chunks:
        assert c.repository_id == "test_repo_01"
        assert c.repository_name == "owner/sample_repo"
        assert c.start_line >= 1
        assert c.end_line >= c.start_line
        assert c.content.strip()
        assert c.token_estimate <= test_settings.max_chunk_tokens + 20

    auth_chunks = [c for c in chunks if c.file_path == "services/auth.py" and c.symbol_name == "AuthService"]
    assert len(auth_chunks) >= 1
    assert "class AuthService" in auth_chunks[0].content

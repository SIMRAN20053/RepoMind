"""Tests for CodeAnalyzer AST parsing, dependencies, routes, and repository stats."""

from __future__ import annotations

from pathlib import Path

from backend.services.code_analyzer import CodeAnalyzer
from backend.services.repository_processor import RepositoryFileProcessor


def test_code_analyzer_extracts_symbols_deps_routes_and_stats(test_settings, sample_repo: Path):
    processed = RepositoryFileProcessor(test_settings).process(sample_repo)
    analysis = CodeAnalyzer().analyze(processed)

    assert analysis.stats.primary_language == "Python"
    assert "main.py" in analysis.entry_points
    assert "requirements.txt" in analysis.config_files
    assert "pyproject.toml" in analysis.config_files
    assert "web/package.json" in analysis.config_files

    assert "FastAPI" in analysis.frameworks_detected
    assert "Pydantic" in analysis.frameworks_detected
    assert "Express" in analysis.frameworks_detected
    assert "React" in analysis.frameworks_detected

    dep_names = {d.name.lower() for d in analysis.dependencies}
    assert {"fastapi", "pydantic", "uvicorn", "express", "react"}.issubset(dep_names)

    symbol_names = {s.name for s in analysis.python_symbols}
    assert "AuthService" in symbol_names
    assert "health_check" in symbol_names
    assert "login" in symbol_names

    route_paths = {(r.method, r.path) for r in analysis.api_endpoints}
    assert ("GET", "/health") in route_paths
    assert ("POST", "/login") in route_paths
    assert ("GET", "/api/items") in route_paths

    assert "services/" in analysis.directory_tree
    assert analysis.readme_excerpt.startswith("# Sample API Service")
    assert analysis.stats.secret_findings_count >= 2

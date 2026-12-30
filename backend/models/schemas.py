"""Comprehensive Pydantic schemas for RepoMind API and service layers."""

from __future__ import annotations

from datetime import datetime, timezone
from enum import Enum
from typing import Any, Dict, List, Literal, Optional

from pydantic import BaseModel, Field


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


class AnalysisStatus(str, Enum):
    PENDING = "pending"
    CLONING = "cloning"
    EXTRACTING = "extracting"
    ANALYZING = "analyzing"
    INDEXING = "indexing"
    GENERATING_INSIGHTS = "generating_insights"
    COMPLETED = "completed"
    FAILED = "failed"


class SourceFile(BaseModel):
    """Extracted source file metadata and redacted content."""

    path: str = Field(..., description="POSIX-style path relative to repository root")
    extension: str = ""
    language: str = "Text"
    size_bytes: int = 0
    line_count: int = 0
    content: str = ""
    is_entry_point: bool = False
    is_config: bool = False
    is_readme: bool = False


class CodeChunk(BaseModel):
    """A semantically meaningful chunk of source code with line metadata."""

    chunk_id: str
    repository_id: str
    repository_name: str
    file_path: str
    language: str
    start_line: int
    end_line: int
    content: str
    symbol_name: Optional[str] = None
    token_estimate: int = 0


class PythonSymbolInfo(BaseModel):
    """AST-extracted Python function or class metadata."""

    name: str
    kind: Literal["class", "function", "async_function"]
    file_path: str
    start_line: int
    end_line: int
    docstring: Optional[str] = None
    methods: List[str] = Field(default_factory=list)


class APIEndpointInfo(BaseModel):
    """Detected API route metadata."""

    method: str
    path: str
    handler: Optional[str] = None
    file_path: str
    line_number: int
    framework: str


class DependencyInfo(BaseModel):
    """Detected dependency parsed from manifest files."""

    name: str
    version: Optional[str] = None
    source_file: str
    ecosystem: str


class DirectoryStat(BaseModel):
    """Aggregated statistics for a top-level directory."""

    directory: str
    file_count: int
    total_lines: int
    total_bytes: int


class RepositoryMetadata(BaseModel):
    """Basic metadata about the analyzed GitHub repository."""

    analysis_id: str
    repo_url: str
    owner: str
    name: str
    full_name: str
    default_branch: Optional[str] = None
    description: Optional[str] = None
    stars: Optional[int] = None
    forks: Optional[int] = None
    open_issues: Optional[int] = None
    license_name: Optional[str] = None
    topics: List[str] = Field(default_factory=list)
    is_private: bool = False
    commit_sha: Optional[str] = None
    analyzed_at: str = Field(default_factory=utc_now_iso)


class RepositoryStats(BaseModel):
    """Quantitative statistics derived directly from extracted files."""

    total_files_scanned: int = 0
    total_files_analyzed: int = 0
    skipped_files: int = 0
    total_lines: int = 0
    total_bytes: int = 0
    primary_language: str = "Unknown"
    language_breakdown: Dict[str, int] = Field(default_factory=dict)
    language_lines: Dict[str, int] = Field(default_factory=dict)
    extension_breakdown: Dict[str, int] = Field(default_factory=dict)
    directory_stats: List[DirectoryStat] = Field(default_factory=list)
    chunks_indexed: int = 0
    analysis_duration_seconds: float = 0.0
    frameworks_detected: List[str] = Field(default_factory=list)
    entry_points: List[str] = Field(default_factory=list)
    config_files: List[str] = Field(default_factory=list)
    secret_findings_count: int = 0


class CodeAnalysisResult(BaseModel):
    """Deterministic static analysis output from CodeAnalyzer."""

    directory_tree: str = ""
    file_paths: List[str] = Field(default_factory=list)
    entry_points: List[str] = Field(default_factory=list)
    config_files: List[str] = Field(default_factory=list)
    frameworks_detected: List[str] = Field(default_factory=list)
    dependencies: List[DependencyInfo] = Field(default_factory=list)
    python_symbols: List[PythonSymbolInfo] = Field(default_factory=list)
    api_endpoints: List[APIEndpointInfo] = Field(default_factory=list)
    imports_by_file: Dict[str, List[str]] = Field(default_factory=dict)
    readme_excerpt: str = ""
    secret_warnings: List[Dict[str, Any]] = Field(default_factory=list)
    stats: RepositoryStats = Field(default_factory=RepositoryStats)


class RepositoryOverviewInsight(BaseModel):
    """Structured AI summary of the repository."""

    summary: str = ""
    purpose: str = ""
    key_components: List[str] = Field(default_factory=list)
    verified_facts: List[str] = Field(default_factory=list)
    assumptions_and_gaps: List[str] = Field(default_factory=list)
    readme_summary: str = ""
    recommendations: List[str] = Field(default_factory=list)
    raw_markdown: str = ""


class ArchitectureInsight(BaseModel):
    """Structured architectural analysis."""

    overview: str = ""
    project_purpose: str = ""
    frontend_backend_separation: str = ""
    api_communication_flow: str = ""
    database_integrations: str = ""
    external_services: str = ""
    major_components: List[Dict[str, str]] = Field(default_factory=list)
    mermaid_diagram: str = ""
    weaknesses: List[str] = Field(default_factory=list)
    recommendations: List[str] = Field(default_factory=list)
    raw_markdown: str = ""


class ReviewIssue(BaseModel):
    """Single code quality or security observation."""

    title: str
    severity: Literal["high", "medium", "low", "info"] = "info"
    category: str = "maintainability"
    file_path: str = "unknown"
    line_reference: Optional[str] = None
    explanation: str = ""
    impact: str = ""
    remediation: str = ""
    confidence: Literal["high", "medium", "low"] = "medium"


class CodeReviewInsight(BaseModel):
    """Preliminary AI-assisted code quality and security review."""

    disclaimer: str = (
        "This is a preliminary AI-assisted review and is not a substitute for "
        "comprehensive static analysis, dynamic testing, or formal security auditing."
    )
    summary: str = ""
    issues: List[ReviewIssue] = Field(default_factory=list)
    raw_markdown: str = ""


class DocumentationBundle(BaseModel):
    """Generated developer documentation artifacts."""

    readme_draft: str = ""
    architecture_doc: str = ""
    module_explanations: str = ""
    api_documentation: str = ""
    onboarding_guide: str = ""
    generated_at: str = Field(default_factory=utc_now_iso)


class SourceReference(BaseModel):
    """Citation pointing to a retrieved code chunk."""

    file_path: str
    language: str
    start_line: int
    end_line: int
    score: Optional[float] = None
    symbol_name: Optional[str] = None
    snippet: str = ""


class AnalysisRecord(BaseModel):
    """Full persisted record for a single repository analysis run."""

    analysis_id: str
    status: AnalysisStatus = AnalysisStatus.PENDING
    progress_percent: int = 0
    current_step: str = "Queued"
    error_message: Optional[str] = None
    metadata: RepositoryMetadata
    analysis: CodeAnalysisResult = Field(default_factory=CodeAnalysisResult)
    overview: Optional[RepositoryOverviewInsight] = None
    architecture: Optional[ArchitectureInsight] = None
    code_review: Optional[CodeReviewInsight] = None
    documentation: Optional[DocumentationBundle] = None
    ai_insights_available: bool = False
    rag_index_available: bool = False
    embedding_model: Optional[str] = None
    embedding_dim: Optional[int] = None
    warnings: List[str] = Field(default_factory=list)


# ============================================================
# API Request / Response Contracts
# ============================================================


class AnalyzeRepositoryRequest(BaseModel):
    repo_url: str = Field(..., description="HTTPS GitHub repository URL")
    github_token: Optional[str] = Field(
        default=None,
        description="Optional personal access token for private repositories",
    )
    run_ai_analysis: bool = Field(
        default=True,
        description="Run Gemini-powered overview, architecture, and review analysis",
    )
    build_rag_index: bool = Field(
        default=True,
        description="Generate embeddings and index repository chunks in ChromaDB",
    )
    run_sync: bool = Field(
        default=False,
        description="If true, wait for full pipeline completion before returning",
    )


class AnalyzeRepositoryResponse(BaseModel):
    analysis_id: str
    status: AnalysisStatus
    message: str


class AnalysisStatusResponse(BaseModel):
    analysis_id: str
    status: AnalysisStatus
    progress_percent: int
    current_step: str
    error_message: Optional[str] = None
    repo_name: str
    repo_url: str
    ai_insights_available: bool = False
    rag_index_available: bool = False
    embedding_model: Optional[str] = None
    embedding_dim: Optional[int] = None
    warnings: List[str] = Field(default_factory=list)


class AnalysisSummaryItem(BaseModel):
    analysis_id: str
    full_name: str
    repo_url: str
    status: AnalysisStatus
    primary_language: str
    total_files_analyzed: int
    chunks_indexed: int
    analyzed_at: str
    ai_insights_available: bool
    rag_index_available: bool


class ChatRequest(BaseModel):
    question: str = Field(..., min_length=2, max_length=2000)
    top_k: Optional[int] = Field(default=None, ge=1, le=25)
    chat_history: List[Dict[str, str]] = Field(default_factory=list)


class ChatResponse(BaseModel):
    analysis_id: str
    question: str
    answer: str
    sources: List[SourceReference] = Field(default_factory=list)
    insufficient_evidence: bool = False
    model_used: str = ""


class GenerateDocsRequest(BaseModel):
    doc_type: Literal[
        "all",
        "readme_draft",
        "architecture_doc",
        "module_explanations",
        "api_documentation",
        "onboarding_guide",
    ] = "all"


class IndexRepositoryResponse(BaseModel):
    analysis_id: str
    chunks_indexed: int
    rag_index_available: bool
    embedding_model: str
    embedding_dim: int
    vector_backend: str
    message: str


class ConfigStatusResponse(BaseModel):
    app_name: str
    version: str
    gemini_configured: bool
    chat_model: str
    embedding_provider: str
    embedding_model: str
    embedding_device: str
    embedding_dimension: int
    vector_backend: str = "chromadb"
    github_token_configured: bool
    rag_top_k: int
    max_file_size_kb: int
    max_files_analyzed: int

export type AnalysisStatus =
  | 'pending'
  | 'cloning'
  | 'extracting'
  | 'analyzing'
  | 'indexing'
  | 'generating_insights'
  | 'completed'
  | 'failed';

export type NavPage =
  | 'dashboard'
  | 'architecture'
  | 'chat'
  | 'review'
  | 'documentation'
  | 'history'
  | 'settings';

export interface SourceFile {
  path: string;
  extension: string;
  language: string;
  size_bytes: number;
  line_count: number;
  content: string;
  is_entry_point: boolean;
  is_config: boolean;
  is_readme: boolean;
}

export interface PythonSymbolInfo {
  name: string;
  kind: 'class' | 'function' | 'async_function';
  file_path: string;
  start_line: number;
  end_line: number;
  docstring?: string | null;
  methods: string[];
}

export interface APIEndpointInfo {
  method: string;
  path: string;
  handler?: string | null;
  file_path: string;
  line_number: number;
  framework: string;
}

export interface DependencyInfo {
  name: string;
  version?: string | null;
  source_file: string;
  ecosystem: string;
}

export interface DirectoryStat {
  directory: string;
  file_count: number;
  total_lines: number;
  total_bytes: number;
}

export interface RepositoryMetadata {
  analysis_id: string;
  repo_url: string;
  owner: string;
  name: string;
  full_name: string;
  default_branch?: string | null;
  description?: string | null;
  stars?: number | null;
  forks?: number | null;
  open_issues?: number | null;
  license_name?: string | null;
  topics: string[];
  is_private: boolean;
  commit_sha?: string | null;
  analyzed_at: string;
}

export interface RepositoryStats {
  total_files_scanned: number;
  total_files_analyzed: number;
  skipped_files: number;
  total_lines: number;
  total_bytes: number;
  primary_language: string;
  language_breakdown: Record<string, number>;
  language_lines: Record<string, number>;
  extension_breakdown: Record<string, number>;
  directory_stats: DirectoryStat[];
  chunks_indexed: number;
  analysis_duration_seconds: number;
  frameworks_detected: string[];
  entry_points: string[];
  config_files: string[];
  secret_findings_count: number;
}

export interface CodeAnalysisResult {
  directory_tree: string;
  file_paths: string[];
  entry_points: string[];
  config_files: string[];
  frameworks_detected: string[];
  dependencies: DependencyInfo[];
  python_symbols: PythonSymbolInfo[];
  api_endpoints: APIEndpointInfo[];
  imports_by_file: Record<string, string[]>;
  readme_excerpt: string;
  secret_warnings: Array<{ pattern_name: string; file_path: string; line_number: number }>;
  stats: RepositoryStats;
}

export interface RepositoryOverviewInsight {
  summary: string;
  purpose: string;
  key_components: string[];
  verified_facts: string[];
  assumptions_and_gaps: string[];
  readme_summary: string;
  recommendations: string[];
  raw_markdown: string;
}

export interface ArchitectureInsight {
  overview: string;
  project_purpose: string;
  frontend_backend_separation: string;
  api_communication_flow: string;
  database_integrations: string;
  external_services: string;
  major_components: Array<{ name: string; path: string; responsibility: string }>;
  mermaid_diagram: string;
  weaknesses: string[];
  recommendations: string[];
  raw_markdown: string;
}

export interface ReviewIssue {
  title: string;
  severity: 'high' | 'medium' | 'low' | 'info';
  category: string;
  file_path: string;
  line_reference?: string | null;
  explanation: string;
  impact: string;
  remediation: string;
  confidence: 'high' | 'medium' | 'low';
}

export interface CodeReviewInsight {
  disclaimer: string;
  summary: string;
  issues: ReviewIssue[];
  raw_markdown: string;
}

export interface DocumentationBundle {
  readme_draft: string;
  architecture_doc: string;
  module_explanations: string;
  api_documentation: string;
  onboarding_guide: string;
  generated_at: string;
}

export interface SourceReference {
  file_path: string;
  language: string;
  start_line: number;
  end_line: number;
  score?: number | null;
  symbol_name?: string | null;
  snippet: string;
}

export interface AnalysisRecord {
  analysis_id: string;
  status: AnalysisStatus;
  progress_percent: number;
  current_step: string;
  error_message?: string | null;
  metadata: RepositoryMetadata;
  analysis: CodeAnalysisResult;
  overview?: RepositoryOverviewInsight | null;
  architecture?: ArchitectureInsight | null;
  code_review?: CodeReviewInsight | null;
  documentation?: DocumentationBundle | null;
  ai_insights_available: boolean;
  rag_index_available: boolean;
  embedding_model?: string | null;
  embedding_dim?: number | null;
  warnings: string[];
}

export interface AnalysisStatusResponse {
  analysis_id: string;
  status: AnalysisStatus;
  progress_percent: number;
  current_step: string;
  error_message?: string | null;
  repo_name: string;
  repo_url: string;
  ai_insights_available: boolean;
  rag_index_available: boolean;
  embedding_model?: string | null;
  embedding_dim?: number | null;
  warnings: string[];
}

export interface AnalysisSummaryItem {
  analysis_id: string;
  full_name: string;
  repo_url: string;
  status: AnalysisStatus;
  primary_language: string;
  total_files_analyzed: number;
  chunks_indexed: number;
  analyzed_at: string;
  ai_insights_available: boolean;
  rag_index_available: boolean;
}

export interface ChatMessage {
  role: 'user' | 'assistant';
  content: string;
  sources?: SourceReference[];
  insufficient_evidence?: boolean;
}

export interface ChatResponse {
  analysis_id: string;
  question: string;
  answer: string;
  sources: SourceReference[];
  insufficient_evidence: boolean;
  model_used: string;
}

export interface IndexRepositoryResponse {
  analysis_id: string;
  chunks_indexed: number;
  rag_index_available: boolean;
  embedding_model: string;
  embedding_dim: number;
  vector_backend: string;
  message: string;
}

export interface ConfigStatusResponse {
  app_name: string;
  version: string;
  gemini_configured: boolean;
  chat_model: string;
  embedding_provider: string;
  embedding_model: string;
  embedding_device: string;
  embedding_dimension: number;
  vector_backend: string;
  github_token_configured: boolean;
  rag_top_k: number;
  max_file_size_kb: number;
  max_files_analyzed: number;
}

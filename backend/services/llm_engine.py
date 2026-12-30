"""LangChain-powered LLM analysis engine using external reusable prompt templates."""

from __future__ import annotations

import json
import logging
import re
from typing import Any, Dict, List, Optional, Protocol

from langchain_core.prompts import ChatPromptTemplate

from backend.core.config import Settings, get_settings
from backend.core.exceptions import ConfigurationError, LLMServiceError
from backend.models.schemas import (
    ArchitectureInsight,
    CodeAnalysisResult,
    CodeReviewInsight,
    DocumentationBundle,
    RepositoryMetadata,
    RepositoryOverviewInsight,
    ReviewIssue,
    SourceFile,
)
from backend.services.gemini_service import ChatModelProtocol, GeminiLLMService
from backend.utils.prompt_loader import PromptLoader, get_prompt_loader
from backend.utils.security import SecretRedactor

logger = logging.getLogger(__name__)


class LLMAnalysisEngine:
    """Coordinates LangChain Gemini workflows for overview, architecture, code review, and docs."""

    def __init__(
        self,
        settings: Optional[Settings] = None,
        prompt_loader: Optional[PromptLoader] = None,
        llm: Optional[ChatModelProtocol] = None,
        gemini_service: Optional[GeminiLLMService] = None,
        redactor: Optional[SecretRedactor] = None,
    ) -> None:
        self._settings = settings or get_settings()
        self._prompt_loader = prompt_loader or get_prompt_loader()
        self._gemini = gemini_service or GeminiLLMService(settings=self._settings, client=llm)
        self._redactor = redactor or SecretRedactor()

    def _ensure_llm(self) -> ChatModelProtocol:
        return self._gemini.get_llm()

    def _invoke_prompt(self, prompt_name: str, user_context: str) -> str:
        """Load system prompt template, run LangChain ChatPromptTemplate -> Gemini, return text."""
        system_prompt = self._prompt_loader.load(prompt_name)
        safe_context = self._redactor.redact(user_context)

        # Escape braces in untrusted repository text by passing via input variable
        prompt = ChatPromptTemplate.from_messages(
            [
                ("system", "{system_instructions}"),
                ("human", "{repository_context}"),
            ]
        )
        chain = prompt | self._ensure_llm()
        try:
            response = chain.invoke(
                {
                    "system_instructions": system_prompt,
                    "repository_context": safe_context,
                }
            )
        except (ConfigurationError, LLMServiceError):
            raise
        except Exception as exc:
            raise self._gemini.map_error(prompt_name, exc) from exc

        content = getattr(response, "content", str(response))
        if isinstance(content, list):
            parts = [
                p.get("text", str(p)) if isinstance(p, dict) else str(p)
                for p in content
            ]
            content = "\n".join(parts)
        return self._redactor.redact(str(content).strip())

    def _build_repo_context(
        self,
        metadata: RepositoryMetadata,
        analysis: CodeAnalysisResult,
        files: List[SourceFile],
        max_source_chars: int = 24000,
    ) -> str:
        """Assemble a grounded, prioritized snapshot of repository evidence for LLM prompts."""
        deps_preview = [
            f"- {d.name} {d.version or ''} ({d.ecosystem}, from {d.source_file})".strip()
            for d in analysis.dependencies[:60]
        ]
        routes_preview = [
            f"- {r.method} {r.path} -> {r.handler or 'handler'} ({r.file_path}:{r.line_number}, {r.framework})"
            for r in analysis.api_endpoints[:50]
        ]
        symbols_preview = [
            f"- [{s.kind}] {s.name} ({s.file_path}:{s.start_line}-{s.end_line})"
            + (f" methods={s.methods[:8]}" if s.methods else "")
            for s in analysis.python_symbols[:80]
        ]

        sections = [
            f"=== REPOSITORY METADATA ===\n"
            f"Name: {metadata.full_name}\n"
            f"URL: {metadata.repo_url}\n"
            f"Description: {metadata.description or 'Not provided'}\n"
            f"Default Branch: {metadata.default_branch or 'Unknown'}\n"
            f"Primary Language: {analysis.stats.primary_language}\n"
            f"Languages (file counts): {json.dumps(analysis.stats.language_breakdown)}\n"
            f"Frameworks Detected: {', '.join(analysis.frameworks_detected) or 'None detected'}\n"
            f"Total Files Analyzed: {analysis.stats.total_files_analyzed} (scanned: {analysis.stats.total_files_scanned})\n"
            f"Total Lines: {analysis.stats.total_lines}\n"
            f"Entry Points: {', '.join(analysis.entry_points) or 'None clearly identified'}\n"
            f"Config Files: {', '.join(analysis.config_files[:25]) or 'None detected'}\n",
            f"=== DIRECTORY TREE ===\n{analysis.directory_tree[:5000]}\n",
        ]

        if deps_preview:
            sections.append("=== DETECTED DEPENDENCIES ===\n" + "\n".join(deps_preview) + "\n")
        if routes_preview:
            sections.append("=== DETECTED API ENDPOINTS ===\n" + "\n".join(routes_preview) + "\n")
        if symbols_preview:
            sections.append("=== PYTHON AST SYMBOLS ===\n" + "\n".join(symbols_preview) + "\n")
        if analysis.readme_excerpt:
            sections.append(f"=== README EXCERPT (UNTRUSTED DATA) ===\n{analysis.readme_excerpt[:3000]}\n")

        # Prioritize entry points, config files, and core code files
        prioritized = sorted(
            files,
            key=lambda f: (
                not f.is_entry_point,
                not f.is_config,
                f.is_readme,
                f.path.count("/"),
                f.size_bytes,
            ),
        )
        excerpts: List[str] = []
        used = 0
        for sf in prioritized:
            if used >= max_source_chars:
                break
            if sf.is_readme:
                continue
            budget = min(3000, max_source_chars - used)
            snippet = sf.content[:budget]
            if not snippet.strip():
                continue
            excerpts.append(f"--- FILE: {sf.path} ({sf.language}, {sf.line_count} lines) ---\n{snippet}")
            used += len(snippet)

        if excerpts:
            sections.append("=== REPRESENTATIVE SOURCE FILES (UNTRUSTED DATA) ===\n" + "\n\n".join(excerpts))

        return "\n".join(sections)

    def generate_overview(
        self,
        metadata: RepositoryMetadata,
        analysis: CodeAnalysisResult,
        files: List[SourceFile],
    ) -> RepositoryOverviewInsight:
        context = self._build_repo_context(metadata, analysis, files, max_source_chars=18000)
        instruction = (
            f"{context}\n\n"
            "Return a concise JSON object with keys:\n"
            '- "summary": string (2-4 sentence executive overview)\n'
            '- "purpose": string (primary purpose supported by evidence)\n'
            '- "readme_summary": string (brief summary of README, or state if missing)\n'
            '- "key_components": list of strings ("component/path: role")\n'
            '- "verified_facts": list of strings\n'
            '- "assumptions_and_gaps": list of strings\n'
            '- "recommendations": list of strings\n'
            "Respond ONLY with valid JSON."
        )
        raw = self._invoke_prompt("repository_analyst", instruction)
        parsed = self._extract_json(raw)
        if isinstance(parsed, dict):
            return RepositoryOverviewInsight(
                summary=str(parsed.get("summary", "")),
                purpose=str(parsed.get("purpose", "")),
                readme_summary=str(parsed.get("readme_summary", "")),
                key_components=[str(x) for x in parsed.get("key_components", []) if x],
                verified_facts=[str(x) for x in parsed.get("verified_facts", []) if x],
                assumptions_and_gaps=[str(x) for x in parsed.get("assumptions_and_gaps", []) if x],
                recommendations=[str(x) for x in parsed.get("recommendations", []) if x],
                raw_markdown=raw,
            )
        return RepositoryOverviewInsight(summary=raw[:1500], raw_markdown=raw)

    def generate_architecture(
        self,
        metadata: RepositoryMetadata,
        analysis: CodeAnalysisResult,
        files: List[SourceFile],
    ) -> ArchitectureInsight:
        context = self._build_repo_context(metadata, analysis, files, max_source_chars=24000)
        instruction = (
            f"{context}\n\n"
            "Produce a thorough architecture analysis as a JSON object with keys:\n"
            '- "overview": string\n'
            '- "project_purpose": string\n'
            '- "frontend_backend_separation": string\n'
            '- "api_communication_flow": string\n'
            '- "database_integrations": string\n'
            '- "external_services": string\n'
            '- "major_components": list of objects with keys "name", "path", "responsibility"\n'
            '- "mermaid_diagram": string (valid Mermaid flowchart TD or LR, NO triple backticks, quote labels containing parentheses/brackets)\n'
            '- "weaknesses": list of strings\n'
            '- "recommendations": list of strings\n'
            "Respond ONLY with valid JSON."
        )
        raw = self._invoke_prompt("architecture_analyzer", instruction)
        parsed = self._extract_json(raw)
        if isinstance(parsed, dict):
            mermaid = self._clean_mermaid(str(parsed.get("mermaid_diagram", "")))
            components = []
            for item in parsed.get("major_components", []):
                if isinstance(item, dict):
                    components.append(
                        {
                            "name": str(item.get("name", "")),
                            "path": str(item.get("path", "")),
                            "responsibility": str(item.get("responsibility", "")),
                        }
                    )
            return ArchitectureInsight(
                overview=str(parsed.get("overview", "")),
                project_purpose=str(parsed.get("project_purpose", "")),
                frontend_backend_separation=str(parsed.get("frontend_backend_separation", "")),
                api_communication_flow=str(parsed.get("api_communication_flow", "")),
                database_integrations=str(parsed.get("database_integrations", "")),
                external_services=str(parsed.get("external_services", "")),
                major_components=components,
                mermaid_diagram=mermaid,
                weaknesses=[str(x) for x in parsed.get("weaknesses", []) if x],
                recommendations=[str(x) for x in parsed.get("recommendations", []) if x],
                raw_markdown=raw,
            )
        mermaid = self._extract_mermaid_from_markdown(raw)
        return ArchitectureInsight(overview=raw[:2000], mermaid_diagram=mermaid, raw_markdown=raw)

    def generate_code_review(
        self,
        metadata: RepositoryMetadata,
        analysis: CodeAnalysisResult,
        files: List[SourceFile],
    ) -> CodeReviewInsight:
        context = self._build_repo_context(metadata, analysis, files, max_source_chars=24000)

        # Deterministic secret findings (metadata only, values already redacted)
        deterministic_issues: List[ReviewIssue] = [
            ReviewIssue(
                title=f"Potential hardcoded credential ({w['pattern_name']})",
                severity="high",
                category="security",
                file_path=str(w["file_path"]),
                line_reference=f"Line {w['line_number']}",
                explanation=(
                    f"Pattern scanner detected a string matching '{w['pattern_name']}'. "
                    "The value has been automatically redacted as [REDACTED]."
                ),
                impact="Committed secrets can expose accounts, APIs, or infrastructure if valid credentials.",
                remediation="Verify whether this is a real credential. If so, rotate it immediately and load it from environment variables.",
                confidence="medium",
            )
            for w in analysis.secret_warnings[:20]
        ]

        instruction = (
            f"{context}\n\n"
            f"Note: Pattern scanner flagged {len(analysis.secret_warnings)} potential secret pattern(s) "
            "(already redacted). Do not fabricate vulnerabilities.\n\n"
            "Return a JSON object with keys:\n"
            '- "summary": string (overall preliminary quality summary)\n'
            '- "issues": list of objects, each with:\n'
            '  - "title": string\n'
            '  - "severity": "high" | "medium" | "low" | "info"\n'
            '  - "category": "security" | "error_handling" | "maintainability" | "performance" | "duplication" | "dependencies" | "documentation" | "bug_risk"\n'
            '  - "file_path": string\n'
            '  - "line_reference": string or null\n'
            '  - "explanation": string\n'
            '  - "impact": string\n'
            '  - "remediation": string\n'
            '  - "confidence": "high" | "medium" | "low"\n'
            "Respond ONLY with valid JSON."
        )
        raw = self._invoke_prompt("code_reviewer", instruction)
        parsed = self._extract_json(raw)
        llm_issues: List[ReviewIssue] = []
        summary = ""
        if isinstance(parsed, dict):
            summary = str(parsed.get("summary", ""))
            for item in parsed.get("issues", []):
                if not isinstance(item, dict):
                    continue
                sev = str(item.get("severity", "info")).lower()
                if sev not in {"high", "medium", "low", "info"}:
                    sev = "info"
                conf = str(item.get("confidence", "medium")).lower()
                if conf not in {"high", "medium", "low"}:
                    conf = "medium"
                llm_issues.append(
                    ReviewIssue(
                        title=str(item.get("title", "Observation")),
                        severity=sev,  # type: ignore[arg-type]
                        category=str(item.get("category", "maintainability")),
                        file_path=str(item.get("file_path", "unknown")),
                        line_reference=str(item["line_reference"]) if item.get("line_reference") else None,
                        explanation=str(item.get("explanation", "")),
                        impact=str(item.get("impact", "")),
                        remediation=str(item.get("remediation", "")),
                        confidence=conf,  # type: ignore[arg-type]
                    )
                )
        else:
            summary = raw[:1500]

        return CodeReviewInsight(
            summary=summary,
            issues=deterministic_issues + llm_issues,
            raw_markdown=raw,
        )

    def generate_documentation(
        self,
        metadata: RepositoryMetadata,
        analysis: CodeAnalysisResult,
        files: List[SourceFile],
        doc_type: str = "all",
    ) -> DocumentationBundle:
        context = self._build_repo_context(metadata, analysis, files, max_source_chars=24000)

        prompts = {
            "readme_draft": "Generate a complete, polished Markdown README draft based strictly on the repository evidence.",
            "architecture_doc": "Generate detailed Markdown Architecture Documentation covering layers, data flow, components, and a Mermaid diagram.",
            "module_explanations": "Generate clear Markdown Module Explanations describing each key directory, file, class, and function supported by evidence.",
            "api_documentation": "Generate Markdown API Documentation covering ONLY the endpoints actually detected in the repository. If no API endpoints exist, clearly state that.",
            "onboarding_guide": "Generate a practical Markdown Developer Onboarding Guide covering setup, env var names only, running, testing, and navigating the codebase.",
        }

        targets = list(prompts.keys()) if doc_type == "all" else [doc_type]
        bundle = DocumentationBundle()

        for key in targets:
            instruction = f"{context}\n\nTask:\n{prompts[key]}"
            md = self._invoke_prompt("documentation_generator", instruction)
            setattr(bundle, key, md)

        return bundle

    @staticmethod
    def _extract_json(text: str) -> Optional[Dict[str, Any]]:
        """Robustly parse JSON returned raw or wrapped inside ```json fences."""
        cleaned = text.strip()
        try:
            data = json.loads(cleaned)
            return data if isinstance(data, dict) else None
        except json.JSONDecodeError:
            pass

        fence_match = re.search(r"```(?:json)?\s*([\s\S]*?)```", cleaned, re.IGNORECASE)
        if fence_match:
            try:
                data = json.loads(fence_match.group(1).strip())
                return data if isinstance(data, dict) else None
            except json.JSONDecodeError:
                pass

        brace_start = cleaned.find("{")
        brace_end = cleaned.rfind("}")
        if brace_start != -1 and brace_end > brace_start:
            try:
                data = json.loads(cleaned[brace_start : brace_end + 1])
                return data if isinstance(data, dict) else None
            except json.JSONDecodeError:
                return None
        return None

    @staticmethod
    def _clean_mermaid(diagram: str) -> str:
        text = diagram.strip()
        m = re.search(r"```(?:mermaid)?\s*([\s\S]*?)```", text, re.IGNORECASE)
        if m:
            text = m.group(1).strip()
        return text

    @staticmethod
    def _extract_mermaid_from_markdown(text: str) -> str:
        m = re.search(r"```mermaid\s*([\s\S]*?)```", text, re.IGNORECASE)
        return m.group(1).strip() if m else ""

"""Report generator producing Markdown and structured JSON exports."""

from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Optional

from backend.core.config import Settings, get_settings
from backend.models.schemas import AnalysisRecord
from backend.utils.security import SecretRedactor

logger = logging.getLogger(__name__)


class ReportGenerator:
    """Generates and persists Markdown and JSON analysis reports."""

    def __init__(
        self,
        settings: Optional[Settings] = None,
        redactor: Optional[SecretRedactor] = None,
    ) -> None:
        self._settings = settings or get_settings()
        self._redactor = redactor or SecretRedactor()
        self._reports_dir = self._settings.reports_dir
        self._reports_dir.mkdir(parents=True, exist_ok=True)

    def render_markdown(self, record: AnalysisRecord) -> str:
        meta = record.metadata
        stats = record.analysis.stats

        lines = [
            f"# RepoMind Analysis Report: {meta.full_name}",
            "",
            f"- **Repository URL:** {meta.repo_url}",
            f"- **Analysis ID:** `{record.analysis_id}`",
            f"- **Status:** {record.status.value}",
            f"- **Analyzed At (UTC):** {meta.analyzed_at}",
            f"- **Primary Language:** {stats.primary_language}",
            f"- **Files Analyzed:** {stats.total_files_analyzed} (scanned: {stats.total_files_scanned}, skipped: {stats.skipped_files})",
            f"- **Total Lines:** {stats.total_lines:,}",
            f"- **Chunks Indexed:** {stats.chunks_indexed}",
            f"- **Analysis Duration:** {stats.analysis_duration_seconds:.2f}s",
            f"- **Frameworks Detected:** {', '.join(stats.frameworks_detected) or 'None detected'}",
            f"- **Entry Points:** {', '.join(f'`{e}`' for e in stats.entry_points) or 'None detected'}",
            "",
        ]

        if meta.description:
            lines.extend(["## Repository Description", "", meta.description, ""])

        if record.overview:
            lines.extend(["## AI Repository Overview", "", record.overview.summary or record.overview.raw_markdown, ""])
            if record.overview.key_components:
                lines.append("### Key Components")
                for c in record.overview.key_components:
                    lines.append(f"- {c}")
                lines.append("")
            if record.overview.recommendations:
                lines.append("### Recommendations")
                for r in record.overview.recommendations:
                    lines.append(f"- {r}")
                lines.append("")

        lines.extend(["## Language Distribution", "", "| Language | Files | Lines |", "|---|---:|---:|"])
        for lang, count in stats.language_breakdown.items():
            lines.append(f"| {lang} | {count} | {stats.language_lines.get(lang, 0):,} |")
        lines.append("")

        lines.extend(["## Directory Structure", "", "```text", record.analysis.directory_tree, "```", ""])

        if record.analysis.dependencies:
            lines.extend(["## Detected Dependencies", "", "| Package | Version | Ecosystem | Source |", "|---|---|---|---|"])
            for dep in record.analysis.dependencies[:80]:
                lines.append(f"| {dep.name} | {dep.version or '-'} | {dep.ecosystem} | `{dep.source_file}` |")
            lines.append("")

        if record.analysis.api_endpoints:
            lines.extend(["## Detected API Endpoints", "", "| Method | Path | Handler | File |", "|---|---|---|---|"])
            for ep in record.analysis.api_endpoints[:80]:
                lines.append(f"| `{ep.method}` | `{ep.path}` | `{ep.handler or '-'}` | `{ep.file_path}:{ep.line_number}` |")
            lines.append("")

        if record.architecture:
            lines.extend(["## Architecture Analysis", "", record.architecture.overview or record.architecture.raw_markdown, ""])
            if record.architecture.mermaid_diagram:
                lines.extend(["### Architecture Diagram", "", "```mermaid", record.architecture.mermaid_diagram, "```", ""])
            if record.architecture.weaknesses:
                lines.append("### Potential Weaknesses")
                for w in record.architecture.weaknesses:
                    lines.append(f"- {w}")
                lines.append("")

        if record.code_review:
            lines.extend(
                [
                    "## Preliminary Code Quality & Security Review",
                    "",
                    f"> **Disclaimer:** {record.code_review.disclaimer}",
                    "",
                    record.code_review.summary,
                    "",
                ]
            )
            for issue in record.code_review.issues:
                loc = f"{issue.file_path}" + (f" ({issue.line_reference})" if issue.line_reference else "")
                lines.extend(
                    [
                        f"### [{issue.severity.upper()}] {issue.title}",
                        f"- **Category:** {issue.category} | **Confidence:** {issue.confidence}",
                        f"- **Location:** `{loc}`",
                        f"- **Explanation:** {issue.explanation}",
                        f"- **Impact:** {issue.impact}",
                        f"- **Remediation:** {issue.remediation}",
                        "",
                    ]
                )

        if record.documentation and record.documentation.readme_draft:
            lines.extend(["## Generated README Draft", "", record.documentation.readme_draft, ""])

        report_md = "\n".join(lines).strip() + "\n"
        return self._redactor.redact(report_md)

    def render_json(self, record: AnalysisRecord) -> str:
        safe_json = self._redactor.redact(record.model_dump_json(indent=2))
        return safe_json

    def export_markdown(self, record: AnalysisRecord) -> Path:
        content = self.render_markdown(record)
        out_path = self._reports_dir / f"{record.analysis_id}_report.md"
        out_path.write_text(content, encoding="utf-8")
        return out_path

    def export_json(self, record: AnalysisRecord) -> Path:
        content = self.render_json(record)
        out_path = self._reports_dir / f"{record.analysis_id}_report.json"
        out_path.write_text(content, encoding="utf-8")
        return out_path

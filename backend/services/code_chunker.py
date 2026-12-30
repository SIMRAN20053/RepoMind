"""AST-aware and language-aware source code chunker preserving line metadata."""

from __future__ import annotations

import ast
import hashlib
import logging
from typing import List, Optional, Tuple

from langchain_text_splitters import Language, RecursiveCharacterTextSplitter

from backend.core.config import Settings, get_settings
from backend.models.schemas import CodeChunk, SourceFile
from backend.utils.security import estimate_tokens

logger = logging.getLogger(__name__)

_LANG_MAP = {
    "Python": Language.PYTHON,
    "JavaScript": Language.JS,
    "TypeScript": Language.TS,
    "Java": Language.JAVA,
    "Kotlin": Language.KOTLIN,
    "Go": Language.GO,
    "Rust": Language.RUST,
    "C": Language.C,
    "C++": Language.CPP,
    "C#": Language.CSHARP,
    "Ruby": Language.RUBY,
    "PHP": Language.PHP,
    "Swift": Language.SWIFT,
    "Scala": Language.SCALA,
    "HTML": Language.HTML,
    "Markdown": Language.MARKDOWN,
    "reStructuredText": Language.RST,
}


class CodeChunker:
    """Splits repository source files into meaningful chunks with exact line numbers."""

    def __init__(self, settings: Optional[Settings] = None) -> None:
        self._settings = settings or get_settings()
        self._chunk_size = self._settings.chunk_size
        self._chunk_overlap = self._settings.chunk_overlap
        self._max_tokens = self._settings.max_chunk_tokens
        self._embedding_model = self._settings.embedding_model

    def chunk_files(
        self,
        files: List[SourceFile],
        repository_id: str,
        repository_name: str,
    ) -> List[CodeChunk]:
        chunks: List[CodeChunk] = []
        for sf in files:
            chunks.extend(
                self.chunk_file(
                    sf,
                    repository_id=repository_id,
                    repository_name=repository_name,
                )
            )
        logger.info("Created %d chunks across %d files for %s", len(chunks), len(files), repository_name)
        return chunks

    def chunk_file(
        self,
        sf: SourceFile,
        repository_id: str,
        repository_name: str,
    ) -> List[CodeChunk]:
        if not sf.content.strip():
            return []

        if sf.language == "Python":
            raw_segments = self._chunk_python_ast(sf.content)
        else:
            raw_segments = self._split_with_langchain(sf.content, sf.language)

        chunks: List[CodeChunk] = []
        for idx, (text, start_line, end_line, symbol_name) in enumerate(raw_segments):
            cleaned = text.strip("\n")
            if not cleaned.strip():
                continue

            # Enforce embedding token cap by sub-splitting if needed
            sub_parts = self._enforce_token_limit(cleaned, start_line, end_line, sf.language, symbol_name)
            for sub_idx, (sub_text, s_line, e_line, sym) in enumerate(sub_parts):
                token_est = estimate_tokens(sub_text, model=self._embedding_model)
                digest = hashlib.sha1(
                    f"{repository_id}:{sf.path}:{s_line}:{e_line}:{idx}:{sub_idx}".encode("utf-8")
                ).hexdigest()[:12]
                chunks.append(
                    CodeChunk(
                        chunk_id=f"{repository_id}_{digest}",
                        repository_id=repository_id,
                        repository_name=repository_name,
                        file_path=sf.path,
                        language=sf.language,
                        start_line=s_line,
                        end_line=e_line,
                        content=sub_text,
                        symbol_name=sym,
                        token_estimate=token_est,
                    )
                )
        return chunks

    def _chunk_python_ast(self, content: str) -> List[Tuple[str, int, int, Optional[str]]]:
        """Extract top-level Python definitions cleanly; group module-level glue code."""
        lines = content.splitlines()
        try:
            tree = ast.parse(content)
        except SyntaxError:
            return self._split_with_langchain(content, "Python")

        top_defs = [
            n
            for n in tree.body
            if isinstance(n, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef))
        ]
        if not top_defs:
            return self._split_with_langchain(content, "Python")

        segments: List[Tuple[str, int, int, Optional[str]]] = []
        cursor = 1  # 1-indexed line number

        for node in top_defs:
            node_start = node.lineno
            if node.decorator_list:
                node_start = min(node_start, *(d.lineno for d in node.decorator_list))
            node_end = getattr(node, "end_lineno", node.lineno) or node.lineno

            # Capture preceding module-level lines (imports, constants, config)
            if node_start > cursor:
                prefix = "\n".join(lines[cursor - 1 : node_start - 1])
                if prefix.strip():
                    for seg_text, seg_s, seg_e, _ in self._split_with_langchain(prefix, "Python"):
                        segments.append((seg_text, cursor + seg_s - 1, cursor + seg_e - 1, "module_header" if cursor == 1 else None))

            node_text = "\n".join(lines[node_start - 1 : node_end])
            if len(node_text) <= self._chunk_size * 1.25:
                segments.append((node_text, node_start, node_end, node.name))
            else:
                # Split oversized class/function with language-aware splitter while preserving symbol name
                sub_segs = self._split_with_langchain(node_text, "Python")
                for seg_text, seg_s, seg_e, _ in sub_segs:
                    segments.append((seg_text, node_start + seg_s - 1, node_start + seg_e - 1, node.name))

            cursor = node_end + 1

        # Trailing module-level lines (e.g. if __name__ == "__main__":)
        if cursor <= len(lines):
            tail = "\n".join(lines[cursor - 1 :])
            if tail.strip():
                for seg_text, seg_s, seg_e, _ in self._split_with_langchain(tail, "Python"):
                    segments.append((seg_text, cursor + seg_s - 1, cursor + seg_e - 1, None))

        return segments

    def _split_with_langchain(self, content: str, language: str) -> List[Tuple[str, int, int, Optional[str]]]:
        """Use LangChain language-aware splitter and compute exact line spans."""
        lc_lang = _LANG_MAP.get(language)
        if lc_lang is not None:
            splitter = RecursiveCharacterTextSplitter.from_language(
                language=lc_lang,
                chunk_size=self._chunk_size,
                chunk_overlap=self._chunk_overlap,
            )
        else:
            splitter = RecursiveCharacterTextSplitter(
                chunk_size=self._chunk_size,
                chunk_overlap=self._chunk_overlap,
            )

        pieces = splitter.split_text(content)
        results: List[Tuple[str, int, int, Optional[str]]] = []
        search_from = 0

        for piece in pieces:
            if not piece.strip():
                continue
            pos = content.find(piece, search_from)
            if pos == -1:
                pos = content.find(piece)
            if pos != -1:
                start_line = content.count("\n", 0, pos) + 1
                end_line = start_line + piece.count("\n")
                # Allow overlapping next search slightly before end
                search_from = max(0, pos + max(1, len(piece) - self._chunk_overlap - 10))
            else:
                start_line = 1
                end_line = max(1, piece.count("\n") + 1)
            results.append((piece, start_line, end_line, None))

        return results

    def _enforce_token_limit(
        self,
        text: str,
        start_line: int,
        end_line: int,
        language: str,
        symbol_name: Optional[str],
    ) -> List[Tuple[str, int, int, Optional[str]]]:
        tokens = estimate_tokens(text, model=self._embedding_model)
        if tokens <= self._max_tokens:
            return [(text, start_line, end_line, symbol_name)]

        # Sub-split aggressively by line chunks to respect token budget
        lines = text.splitlines()
        if len(lines) <= 1:
            max_chars = max(200, self._max_tokens * 3)
            return [
                (text[i : i + max_chars], start_line, end_line, symbol_name)
                for i in range(0, len(text), max_chars)
            ]

        parts: List[Tuple[str, int, int, Optional[str]]] = []
        current_lines: List[str] = []
        part_start = start_line

        for idx, line in enumerate(lines):
            candidate = "\n".join(current_lines + [line])
            if current_lines and estimate_tokens(candidate, model=self._embedding_model) > self._max_tokens:
                part_end = part_start + len(current_lines) - 1
                parts.append(("\n".join(current_lines), part_start, part_end, symbol_name))
                current_lines = [line]
                part_start = start_line + idx
            else:
                current_lines.append(line)

        if current_lines:
            part_end = min(end_line, part_start + len(current_lines) - 1)
            parts.append(("\n".join(current_lines), part_start, max(part_start, part_end), symbol_name))

        return parts

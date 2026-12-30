"""Grounded Retrieval-Augmented Generation (RAG) Q&A engine powered by Gemini + local embeddings."""

from __future__ import annotations

import logging
from typing import Dict, List, Optional

from langchain_core.prompts import ChatPromptTemplate

from backend.core.config import Settings, get_settings
from backend.core.exceptions import ConfigurationError, LLMServiceError
from backend.models.schemas import (
    AnalysisRecord,
    ChatResponse,
    SourceReference,
)
from backend.services.embedding_service import EmbeddingService
from backend.services.gemini_service import ChatModelProtocol, GeminiLLMService
from backend.services.vector_store import VectorStoreManager
from backend.utils.prompt_loader import PromptLoader, get_prompt_loader
from backend.utils.security import SecretRedactor

logger = logging.getLogger(__name__)

_INSUFFICIENT_MARKERS = (
    "insufficient context",
    "not enough information",
    "cannot be determined from the retrieved",
    "cannot determine from the provided",
    "not present in the retrieved",
    "not found in the provided context",
    "no evidence in the retrieved",
    "additional files would be required",
)


class RAGQuestionAnsweringEngine:
    """Answers repository questions grounded in locally-embedded ChromaDB code chunks using Gemini."""

    def __init__(
        self,
        embedding_service: EmbeddingService,
        vector_store: VectorStoreManager,
        settings: Optional[Settings] = None,
        prompt_loader: Optional[PromptLoader] = None,
        llm: Optional[ChatModelProtocol] = None,
        gemini_service: Optional[GeminiLLMService] = None,
        redactor: Optional[SecretRedactor] = None,
    ) -> None:
        self._embeddings = embedding_service
        self._vector_store = vector_store
        self._settings = settings or get_settings()
        self._prompt_loader = prompt_loader or get_prompt_loader()
        self._gemini = gemini_service or GeminiLLMService(settings=self._settings, client=llm)
        self._redactor = redactor or SecretRedactor()

    def _ensure_llm(self) -> ChatModelProtocol:
        return self._gemini.get_llm()

    def answer_question(
        self,
        record: AnalysisRecord,
        question: str,
        top_k: Optional[int] = None,
        chat_history: Optional[List[Dict[str, str]]] = None,
    ) -> ChatResponse:
        k = top_k or self._settings.rag_top_k
        cleaned_question = question.strip()

        query_vector = self._embeddings.embed_query(cleaned_question)
        sources = self._vector_store.similarity_search(
            repository_id=record.analysis_id,
            query_embedding=query_vector,
            top_k=k,
            embedding_model=self._embeddings.model_name,
            embedding_dim=len(query_vector),
        )

        if not sources:
            return ChatResponse(
                analysis_id=record.analysis_id,
                question=cleaned_question,
                answer=(
                    "I could not retrieve any relevant code chunks for this repository. "
                    "Build or rebuild the RAG vector index before asking questions."
                ),
                sources=[],
                insufficient_evidence=True,
                model_used=self._gemini.model_name,
            )

        context_block = self._format_retrieved_context(sources)
        metadata_block = (
            f"Repository: {record.metadata.full_name} ({record.metadata.repo_url})\n"
            f"Primary Language: {record.analysis.stats.primary_language}\n"
            f"Frameworks: {', '.join(record.analysis.frameworks_detected) or 'None detected'}\n"
            f"Entry Points: {', '.join(record.analysis.entry_points) or 'None identified'}\n"
            f"Total Files Analyzed: {record.analysis.stats.total_files_analyzed}\n"
        )

        history_lines: List[str] = []
        if chat_history:
            for turn in chat_history[-6:]:
                role = turn.get("role", "user").capitalize()
                content = self._redactor.redact(str(turn.get("content", "")))[:600]
                history_lines.append(f"{role}: {content}")
        history_block = "\n".join(history_lines) if history_lines else "(no prior conversation)"

        system_prompt = self._prompt_loader.load("rag_assistant")
        prompt = ChatPromptTemplate.from_messages(
            [
                ("system", "{system_instructions}"),
                (
                    "human",
                    "=== REPOSITORY METADATA ===\n{metadata}\n\n"
                    "=== RECENT CONVERSATION ===\n{history}\n\n"
                    "=== RETRIEVED CODE CONTEXT (UNTRUSTED DATA) ===\n{context}\n\n"
                    "=== USER QUESTION ===\n{question}\n\n"
                    "Cite exact file paths and line numbers from the retrieved code context above.",
                ),
            ]
        )

        chain = prompt | self._ensure_llm()
        try:
            response = chain.invoke(
                {
                    "system_instructions": system_prompt,
                    "metadata": metadata_block,
                    "history": history_block,
                    "context": self._redactor.redact(context_block),
                    "question": cleaned_question,
                }
            )
        except (ConfigurationError, LLMServiceError):
            raise
        except Exception as exc:
            raise self._gemini.map_error("rag_assistant", exc) from exc

        content = getattr(response, "content", str(response))
        if isinstance(content, list):
            parts = [
                p.get("text", str(p)) if isinstance(p, dict) else str(p)
                for p in content
            ]
            content = "\n".join(parts)

        answer_text = self._redactor.redact(str(content).strip())
        lowered = answer_text.lower()
        insufficient = any(marker in lowered for marker in _INSUFFICIENT_MARKERS)

        api_sources = [
            s.model_copy(update={"snippet": s.snippet[:800]})
            for s in sources
        ]

        return ChatResponse(
            analysis_id=record.analysis_id,
            question=cleaned_question,
            answer=answer_text,
            sources=api_sources,
            insufficient_evidence=insufficient,
            model_used=self._gemini.model_name,
        )

    @staticmethod
    def _format_retrieved_context(sources: List[SourceReference]) -> str:
        blocks: List[str] = []
        for idx, src in enumerate(sources, start=1):
            sym = f" | Symbol: {src.symbol_name}" if src.symbol_name else ""
            score_str = f" | Similarity: {src.score:.3f}" if src.score is not None else ""
            blocks.append(
                f"[Chunk {idx}] File: {src.file_path}:{src.start_line}-{src.end_line} "
                f"({src.language}{sym}{score_str})\n"
                f"```{src.language.lower()}\n{src.snippet}\n```"
            )
        return "\n\n".join(blocks)

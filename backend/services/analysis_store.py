"""File-backed persistence store for repository analysis records and source snapshots."""

from __future__ import annotations

import json
import logging
import threading
from pathlib import Path
from typing import Dict, List, Optional

from backend.core.config import Settings, get_settings
from backend.models.schemas import AnalysisRecord, AnalysisSummaryItem, SourceFile
from backend.utils.security import is_safe_path

logger = logging.getLogger(__name__)


class AnalysisStore:
    """Thread-safe JSON persistence layer for analysis records and redacted source snapshots."""

    def __init__(self, settings: Optional[Settings] = None) -> None:
        self._settings = settings or get_settings()
        self._root = self._settings.analyses_store_path
        self._root.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        self._records: Dict[str, AnalysisRecord] = {}
        self._load_existing()

    def _load_existing(self) -> None:
        for path in sorted(self._root.glob("*/record.json")):
            try:
                data = json.loads(path.read_text(encoding="utf-8"))
                record = AnalysisRecord.model_validate(data)
                self._records[record.analysis_id] = record
            except Exception as exc:
                logger.warning("Failed to load persisted analysis %s: %s", path, exc)

    def _record_dir(self, analysis_id: str) -> Path:
        safe_id = "".join(ch for ch in analysis_id if ch.isalnum() or ch in {"-", "_"})
        if not safe_id:
            raise ValueError("Invalid analysis_id")
        return self._root / safe_id

    def save(self, record: AnalysisRecord) -> None:
        with self._lock:
            self._records[record.analysis_id] = record
            rec_dir = self._record_dir(record.analysis_id)
            rec_dir.mkdir(parents=True, exist_ok=True)
            rec_file = rec_dir / "record.json"
            tmp_file = rec_dir / "record.json.tmp"
            tmp_file.write_text(record.model_dump_json(indent=2), encoding="utf-8")
            tmp_file.replace(rec_file)

    def save_sources(self, analysis_id: str, files: List[SourceFile]) -> None:
        """Persist redacted source snapshots so File Explorer and doc generation work after clone cleanup."""
        with self._lock:
            rec_dir = self._record_dir(analysis_id)
            rec_dir.mkdir(parents=True, exist_ok=True)
            sources_file = rec_dir / "sources.json"
            payload = [f.model_dump() for f in files]
            sources_file.write_text(json.dumps(payload), encoding="utf-8")

    def load_sources(self, analysis_id: str) -> List[SourceFile]:
        with self._lock:
            rec_dir = self._record_dir(analysis_id)
            sources_file = rec_dir / "sources.json"
            if not sources_file.is_file():
                return []
            try:
                raw = json.loads(sources_file.read_text(encoding="utf-8"))
                return [SourceFile.model_validate(item) for item in raw]
            except Exception as exc:
                logger.warning("Failed to read sources for %s: %s", analysis_id, exc)
                return []

    def get_source_file(self, analysis_id: str, rel_path: str) -> Optional[SourceFile]:
        normalized = rel_path.replace("\\", "/").lstrip("/")
        if ".." in normalized.split("/"):
            return None
        for sf in self.load_sources(analysis_id):
            if sf.path == normalized:
                return sf
        return None

    def get(self, analysis_id: str) -> Optional[AnalysisRecord]:
        with self._lock:
            return self._records.get(analysis_id)

    def list_summaries(self) -> List[AnalysisSummaryItem]:
        with self._lock:
            items = [
                AnalysisSummaryItem(
                    analysis_id=r.analysis_id,
                    full_name=r.metadata.full_name,
                    repo_url=r.metadata.repo_url,
                    status=r.status,
                    primary_language=r.analysis.stats.primary_language,
                    total_files_analyzed=r.analysis.stats.total_files_analyzed,
                    chunks_indexed=r.analysis.stats.chunks_indexed,
                    analyzed_at=r.metadata.analyzed_at,
                    ai_insights_available=r.ai_insights_available,
                    rag_index_available=r.rag_index_available,
                )
                for r in self._records.values()
            ]
        items.sort(key=lambda x: x.analyzed_at, reverse=True)
        return items

    def delete(self, analysis_id: str) -> bool:
        with self._lock:
            removed = self._records.pop(analysis_id, None) is not None
            rec_dir = self._record_dir(analysis_id)
            if rec_dir.exists() and is_safe_path(self._root, rec_dir):
                import shutil

                shutil.rmtree(rec_dir, ignore_errors=True)
            return removed

"""Vector store manager with embedding-versioned ChromaDB collections and safe local fallback."""

from __future__ import annotations

import hashlib
import json
import logging
import re
from pathlib import Path
from typing import Any, Dict, List, Optional

import numpy as np

from backend.core.config import Settings, get_settings
from backend.core.exceptions import VectorStoreError
from backend.models.schemas import CodeChunk, SourceReference

logger = logging.getLogger(__name__)


def _model_version_tag(embedding_model: Optional[str], embedding_dim: Optional[int] = None) -> str:
    """Create a short, deterministic tag identifying the embedding model + dimension."""
    if not embedding_model:
        return ""
    digest = hashlib.sha1(f"{embedding_model}:{embedding_dim or ''}".encode("utf-8")).hexdigest()[:8]
    return f"v{digest}"


class _LocalCosineCollection:
    """ChromaDB-compatible persistent cosine-similarity collection backed by NumPy + JSON."""

    def __init__(self, path: Path, name: str, metadata: Optional[Dict[str, Any]] = None) -> None:
        self._path = path
        self.name = name
        self.metadata = metadata or {}
        self._ids: List[str] = []
        self._embeddings: List[List[float]] = []
        self._documents: List[str] = []
        self._metadatas: List[Dict[str, Any]] = []
        if self._path.is_file():
            self._load()

    def _load(self) -> None:
        data = json.loads(self._path.read_text(encoding="utf-8"))
        self.metadata = data.get("metadata", {})
        self._ids = data.get("ids", [])
        self._embeddings = data.get("embeddings", [])
        self._documents = data.get("documents", [])
        self._metadatas = data.get("metadatas", [])

    def _save(self) -> None:
        self._path.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            "name": self.name,
            "metadata": self.metadata,
            "ids": self._ids,
            "embeddings": self._embeddings,
            "documents": self._documents,
            "metadatas": self._metadatas,
        }
        tmp = self._path.with_suffix(".tmp")
        tmp.write_text(json.dumps(payload), encoding="utf-8")
        tmp.replace(self._path)

    def add(
        self,
        ids: List[str],
        embeddings: List[List[float]],
        documents: List[str],
        metadatas: List[Dict[str, Any]],
    ) -> None:
        self._ids.extend(ids)
        self._embeddings.extend(embeddings)
        self._documents.extend(documents)
        self._metadatas.extend(metadatas)
        self._save()

    def count(self) -> int:
        return len(self._ids)

    def query(
        self,
        query_embeddings: List[List[float]],
        n_results: int = 8,
        where: Optional[Dict[str, Any]] = None,
        include: Optional[List[str]] = None,
    ) -> Dict[str, List[List[Any]]]:
        if not self._ids or not query_embeddings:
            return {"documents": [[]], "metadatas": [[]], "distances": [[]]}

        q = np.asarray(query_embeddings[0], dtype=np.float32)
        q_norm = float(np.linalg.norm(q)) or 1.0

        candidate_indices = []
        for idx, meta in enumerate(self._metadatas):
            if where and any(meta.get(k) != v for k, v in where.items()):
                continue
            candidate_indices.append(idx)

        if not candidate_indices:
            return {"documents": [[]], "metadatas": [[]], "distances": [[]]}

        mat = np.asarray([self._embeddings[i] for i in candidate_indices], dtype=np.float32)
        if mat.shape[1] != q.shape[0]:
            raise ValueError(
                f"Embedding dimension mismatch: collection has {mat.shape[1]}-dim vectors, "
                f"query has {q.shape[0]}-dim vector."
            )
        norms = np.linalg.norm(mat, axis=1)
        norms = np.where(norms == 0, 1.0, norms)
        sims = (mat @ q) / (norms * q_norm)
        dists = 1.0 - sims

        order = np.argsort(dists)[:n_results]
        docs = [self._documents[candidate_indices[int(i)]] for i in order]
        metas = [self._metadatas[candidate_indices[int(i)]] for i in order]
        distances = [float(dists[int(i)]) for i in order]
        return {"documents": [docs], "metadatas": [metas], "distances": [distances]}


class LocalPersistentVectorClient:
    """ChromaDB-API-compatible persistent fallback used only when chromadb cannot be imported."""

    def __init__(self, persist_dir: Path) -> None:
        self._dir = persist_dir / "local_collections"
        self._dir.mkdir(parents=True, exist_ok=True)
        self._collections: Dict[str, _LocalCosineCollection] = {}

    def _path_for(self, name: str) -> Path:
        return self._dir / f"{name}.json"

    def get_or_create_collection(
        self, name: str, metadata: Optional[Dict[str, Any]] = None
    ) -> _LocalCosineCollection:
        col = self._collections.get(name)
        if col is None:
            col = _LocalCosineCollection(self._path_for(name), name=name, metadata=metadata)
            self._collections[name] = col
        return col

    def get_collection(self, name: str) -> _LocalCosineCollection:
        col = self._collections.get(name)
        if col is not None:
            return col
        path = self._path_for(name)
        if path.is_file():
            col = _LocalCosineCollection(path, name=name)
            self._collections[name] = col
            return col
        raise KeyError(f"Collection '{name}' does not exist")

    def list_collections(self) -> List[Any]:
        names = set(self._collections.keys())
        for p in self._dir.glob("*.json"):
            names.add(p.stem)
        return sorted(names)

    def delete_collection(self, name: str) -> None:
        self._collections.pop(name, None)
        path = self._path_for(name)
        if path.is_file():
            path.unlink()
        else:
            raise KeyError(f"Collection '{name}' does not exist")


class VectorStoreManager:
    """Manages repository-isolated, embedding-versioned vector collections."""

    def __init__(
        self,
        settings: Optional[Settings] = None,
        client: Optional[Any] = None,
    ) -> None:
        self._settings = settings or get_settings()
        self.backend_name: str = "custom"
        self.backend_warning: Optional[str] = None

        if client is not None:
            self._client = client
            self.backend_name = (
                "local_numpy_fallback"
                if isinstance(client, LocalPersistentVectorClient)
                else "chromadb"
            )
        else:
            self._client = self._init_default_client()

    def _init_default_client(self) -> Any:
        persist_dir = self._settings.chroma_persist_dir.resolve()
        persist_dir.mkdir(parents=True, exist_ok=True)
        try:
            import chromadb
            from chromadb.config import Settings as ChromaSettings

            client = chromadb.PersistentClient(
                path=str(persist_dir),
                settings=ChromaSettings(anonymized_telemetry=False),
            )
            self.backend_name = "chromadb"
            return client
        except (ImportError, OSError) as exc:
            self.backend_name = "local_numpy_fallback"
            self.backend_warning = (
                f"ChromaDB could not be loaded in this environment ({exc}); "
                "using persistent local NumPy cosine-similarity fallback."
            )
            logger.warning(self.backend_warning)
            return LocalPersistentVectorClient(persist_dir)

    @staticmethod
    def _base_prefix(repository_id: str) -> str:
        safe = re.sub(r"[^a-zA-Z0-9_-]", "_", repository_id).strip("_").lower()
        return f"repomind_{safe}"[:52]

    @classmethod
    def collection_name(
        cls,
        repository_id: str,
        embedding_model: Optional[str] = None,
        embedding_dim: Optional[int] = None,
    ) -> str:
        """Build a valid, deterministic, optionally embedding-versioned collection name."""
        prefix = cls._base_prefix(repository_id)
        tag = _model_version_tag(embedding_model, embedding_dim)
        name = f"{prefix}_{tag}" if tag else prefix
        name = name[:63].strip("_")
        if len(name) < 3:
            name = f"{name}_col"
        return name

    def _list_collection_names(self) -> List[str]:
        try:
            items = self._client.list_collections()
        except Exception:
            return []
        names: List[str] = []
        for item in items:
            if isinstance(item, str):
                names.append(item)
            elif hasattr(item, "name"):
                names.append(str(item.name))
        return names

    def find_collections_for_repo(self, repository_id: str) -> List[str]:
        """Return all persisted collection names belonging to `repository_id`."""
        prefix = self._base_prefix(repository_id)
        return [
            name
            for name in self._list_collection_names()
            if name == prefix or name.startswith(f"{prefix}_")
        ]

    def index_chunks(
        self,
        repository_id: str,
        chunks: List[CodeChunk],
        embeddings: List[List[float]],
        embedding_model: Optional[str] = None,
        embedding_dim: Optional[int] = None,
    ) -> int:
        """Build a versioned collection FIRST, then clean up old incompatible versions safely."""
        if len(chunks) != len(embeddings):
            raise VectorStoreError(
                f"Chunk/embedding length mismatch: {len(chunks)} chunks vs {len(embeddings)} embeddings."
            )
        if not chunks:
            return 0

        eff_model = embedding_model or self._settings.embedding_model
        eff_dim = embedding_dim or (len(embeddings[0]) if embeddings and embeddings[0] else 0)
        if eff_dim <= 0:
            raise VectorStoreError("Embedding vectors are empty; cannot build vector index.")

        for idx, vec in enumerate(embeddings):
            if len(vec) != eff_dim:
                raise VectorStoreError(
                    f"Inconsistent embedding dimension at chunk {idx}: expected {eff_dim}, got {len(vec)}."
                )

        col_name = self.collection_name(repository_id, eff_model, eff_dim)
        old_collections = [c for c in self.find_collections_for_repo(repository_id) if c != col_name]

        try:
            # Replace only the target versioned collection (preserve old versions until success)
            try:
                self._client.delete_collection(col_name)
            except Exception:
                pass

            collection = self._client.get_or_create_collection(
                name=col_name,
                metadata={
                    "hnsw:space": "cosine",
                    "repository_id": repository_id,
                    "embedding_model": eff_model,
                    "embedding_dim": int(eff_dim),
                },
            )

            ids = [c.chunk_id for c in chunks]
            documents = [c.content for c in chunks]
            metadatas = [
                {
                    "repository_id": c.repository_id,
                    "repository_name": c.repository_name,
                    "file_path": c.file_path,
                    "language": c.language,
                    "start_line": int(c.start_line),
                    "end_line": int(c.end_line),
                    "symbol_name": c.symbol_name or "",
                    "token_estimate": int(c.token_estimate),
                    "embedding_model": eff_model,
                    "embedding_dim": int(eff_dim),
                }
                for c in chunks
            ]

            batch_size = 200
            for start in range(0, len(chunks), batch_size):
                end = start + batch_size
                collection.add(
                    ids=ids[start:end],
                    embeddings=embeddings[start:end],
                    documents=documents[start:end],
                    metadatas=metadatas[start:end],
                )

            logger.info(
                "Indexed %d chunks in collection '%s' (backend=%s, model=%s, dim=%d)",
                len(chunks),
                col_name,
                self.backend_name,
                eff_model,
                eff_dim,
            )
        except Exception as exc:
            raise VectorStoreError(f"Failed to index chunks in vector store: {exc}") from exc

        # Clean up superseded collections ONLY after the replacement succeeded
        for old_name in old_collections:
            try:
                self._client.delete_collection(old_name)
                logger.info("Removed superseded vector collection '%s'", old_name)
            except Exception:
                pass

        return len(chunks)

    def _get_compatible_collection(
        self,
        repository_id: str,
        embedding_model: Optional[str] = None,
        embedding_dim: Optional[int] = None,
    ) -> Any:
        eff_model = embedding_model or self._settings.embedding_model
        target_name = self.collection_name(repository_id, eff_model, embedding_dim)
        try:
            col = self._client.get_collection(target_name)
            self._validate_metadata(col, repository_id, eff_model, embedding_dim)
            return col
        except VectorStoreError:
            raise
        except Exception:
            pass

        # Fallback: check unversioned/legacy collection and strictly validate compatibility
        legacy_candidates = self.find_collections_for_repo(repository_id)
        for name in legacy_candidates:
            try:
                col = self._client.get_collection(name)
            except Exception:
                continue
            self._validate_metadata(col, repository_id, eff_model, embedding_dim)
            return col

        raise VectorStoreError(
            f"Vector index not found for repository analysis '{repository_id}'. "
            "Click 'Build RAG Vector Index' to index it with local embeddings.",
            status_code=404,
        )

    @staticmethod
    def _validate_metadata(
        collection: Any,
        repository_id: str,
        expected_model: Optional[str],
        expected_dim: Optional[int],
    ) -> None:
        meta = getattr(collection, "metadata", None) or {}
        stored_model = meta.get("embedding_model")
        stored_dim = meta.get("embedding_dim")

        if expected_dim and stored_dim and int(stored_dim) != int(expected_dim):
            raise VectorStoreError(
                f"Incompatible embedding dimension for '{repository_id}': "
                f"index uses {stored_dim}-dim vectors ({stored_model or 'unknown'}), "
                f"current model '{expected_model}' uses {expected_dim}-dim vectors. "
                "Click 'Build RAG Vector Index' to safely rebuild the index.",
                status_code=409,
            )
        if expected_model and stored_model and stored_model != expected_model:
            raise VectorStoreError(
                f"Incompatible embedding model for '{repository_id}': "
                f"index was built with '{stored_model}', current model is '{expected_model}'. "
                "Click 'Build RAG Vector Index' to safely rebuild the index.",
                status_code=409,
            )

    def similarity_search(
        self,
        repository_id: str,
        query_embedding: List[float],
        top_k: Optional[int] = None,
        embedding_model: Optional[str] = None,
        embedding_dim: Optional[int] = None,
    ) -> List[SourceReference]:
        """Retrieve top-k chunks scoped strictly to `repository_id` and compatible embedding version."""
        k = top_k or self._settings.rag_top_k
        eff_dim = embedding_dim or len(query_embedding)
        collection = self._get_compatible_collection(
            repository_id=repository_id,
            embedding_model=embedding_model,
            embedding_dim=eff_dim,
        )

        count = collection.count()
        if count == 0:
            return []

        try:
            response = collection.query(
                query_embeddings=[query_embedding],
                n_results=min(k, count),
                where={"repository_id": repository_id},
                include=["documents", "metadatas", "distances"],
            )
        except Exception as exc:
            raise VectorStoreError(f"Vector retrieval failed: {exc}") from exc

        docs = (response.get("documents") or [[]])[0]
        metas = (response.get("metadatas") or [[]])[0]
        dists = (response.get("distances") or [[]])[0]

        results: List[SourceReference] = []
        for doc, meta, dist in zip(docs, metas, dists):
            score = max(0.0, min(1.0, round(1.0 - float(dist), 4))) if dist is not None else None
            results.append(
                SourceReference(
                    file_path=str(meta.get("file_path", "unknown")),
                    language=str(meta.get("language", "Text")),
                    start_line=int(meta.get("start_line", 1)),
                    end_line=int(meta.get("end_line", 1)),
                    score=score,
                    symbol_name=(meta.get("symbol_name") or None),
                    snippet=doc,
                )
            )
        return results

    def collection_count(
        self,
        repository_id: str,
        embedding_model: Optional[str] = None,
        embedding_dim: Optional[int] = None,
    ) -> int:
        try:
            col = self._get_compatible_collection(
                repository_id,
                embedding_model=embedding_model,
                embedding_dim=embedding_dim,
            )
            return int(col.count())
        except Exception:
            return 0

    def delete_collection(self, repository_id: str) -> bool:
        deleted = False
        names = set(self.find_collections_for_repo(repository_id))
        names.add(self.collection_name(repository_id))
        names.add(self.collection_name(repository_id, self._settings.embedding_model))
        for name in names:
            try:
                self._client.delete_collection(name)
                deleted = True
            except Exception:
                continue
        return deleted

"""Local PyTorch + Hugging Face Transformers embedding service with mean pooling and caching."""

from __future__ import annotations

import hashlib
import json
import logging
import threading
from pathlib import Path
from typing import Any, Dict, List, Optional, Protocol, Tuple

from tenacity import retry, retry_if_exception_type, stop_after_attempt, wait_exponential

from backend.core.config import Settings, get_settings
from backend.core.exceptions import ConfigurationError, EmbeddingServiceError

logger = logging.getLogger(__name__)

# Process-wide cache so tokenizer + model load at most once per (model_name, device, max_length).
_MODEL_CACHE: Dict[Tuple[str, str, int], "TransformersMeanPoolEmbedder"] = {}
_MODEL_CACHE_LOCK = threading.Lock()

_DEFAULT_MAX_LENGTH = 256

_KNOWN_DIMENSIONS: Dict[str, int] = {
    "sentence-transformers/all-MiniLM-L6-v2": 384,
    "all-MiniLM-L6-v2": 384,
    "sentence-transformers/all-mpnet-base-v2": 768,
    "all-mpnet-base-v2": 768,
    "BAAI/bge-small-en-v1.5": 384,
    "BAAI/bge-base-en-v1.5": 768,
}


class EmbeddingClientProtocol(Protocol):
    def embed_documents(self, texts: List[str]) -> List[List[float]]: ...
    def embed_query(self, text: str) -> List[float]: ...


def mean_pool_and_normalize(last_hidden_state: Any, attention_mask: Any) -> Any:
    """Apply attention-mask-aware mean pooling and L2 normalization using PyTorch."""
    import torch
    import torch.nn.functional as F

    input_mask_expanded = (
        attention_mask.unsqueeze(-1).expand(last_hidden_state.size()).to(last_hidden_state.dtype)
    )
    sum_embeddings = torch.sum(last_hidden_state * input_mask_expanded, dim=1)
    sum_mask = input_mask_expanded.sum(dim=1).clamp(min=1e-9)
    pooled = sum_embeddings / sum_mask
    return F.normalize(pooled, p=2, dim=1)


class TransformersMeanPoolEmbedder:
    """Native PyTorch + Transformers embedder producing L2-normalized mean-pooled vectors."""

    def __init__(
        self,
        model_name: str = "sentence-transformers/all-MiniLM-L6-v2",
        device: str = "cpu",
        max_length: int = _DEFAULT_MAX_LENGTH,
        batch_size: int = 32,
        tokenizer: Optional[Any] = None,
        model: Optional[Any] = None,
    ) -> None:
        self.model_name = model_name
        self.device = device
        self.max_length = max_length
        self.batch_size = batch_size

        if tokenizer is None or model is None:
            from transformers import AutoModel, AutoTokenizer

            logger.info(
                "Loading tokenizer and model '%s' via transformers on device='%s' (max_length=%d)...",
                model_name,
                device,
                max_length,
            )
            self._tokenizer = AutoTokenizer.from_pretrained(model_name)
            self._model = AutoModel.from_pretrained(model_name)
            self._model.to(device)
            self._model.eval()
            logger.info("Model '%s' loaded in eval mode on '%s'.", model_name, device)
        else:
            self._tokenizer = tokenizer
            self._model = model
            if hasattr(self._model, "eval"):
                self._model.eval()

    def _encode_batch(self, texts: List[str]) -> List[List[float]]:
        import torch

        encoded = self._tokenizer(
            texts,
            padding=True,
            truncation=True,
            max_length=self.max_length,
            return_tensors="pt",
        )
        encoded = {k: v.to(self.device) if hasattr(v, "to") else v for k, v in encoded.items()}

        with torch.no_grad():
            outputs = self._model(**encoded)
            last_hidden_state = outputs.last_hidden_state
            normalized = mean_pool_and_normalize(last_hidden_state, encoded["attention_mask"])

        return [[float(x) for x in row] for row in normalized.cpu().tolist()]

    def embed_documents(self, texts: List[str]) -> List[List[float]]:
        if not texts:
            return []
        all_vectors: List[List[float]] = []
        for start in range(0, len(texts), self.batch_size):
            batch = texts[start : start + self.batch_size]
            all_vectors.extend(self._encode_batch(batch))
        return all_vectors

    def embed_query(self, text: str) -> List[float]:
        vectors = self._encode_batch([text])
        return vectors[0]


class EmbeddingService:
    """Generates normalized local embeddings via native PyTorch + Transformers (no external API calls)."""

    def __init__(
        self,
        settings: Optional[Settings] = None,
        client: Optional[EmbeddingClientProtocol] = None,
        cache_path: Optional[Path] = None,
        embedding_dim: Optional[int] = None,
        max_length: int = _DEFAULT_MAX_LENGTH,
    ) -> None:
        self._settings = settings or get_settings()
        self._provider = self._settings.embedding_provider
        self._model = self._settings.embedding_model
        self._device = self._settings.embedding_device
        self._batch_size = self._settings.embedding_batch_size
        self._max_length = max_length
        self._client = client
        self._cache_path = cache_path or self._settings.embedding_cache_path
        self._known_dim = embedding_dim or _KNOWN_DIMENSIONS.get(self._model, 384)
        self._expected_dim = _KNOWN_DIMENSIONS.get(self._model)
        self._lock = threading.Lock()
        self._cache: Dict[str, List[float]] = self._load_cache()

    @property
    def model_name(self) -> str:
        return self._model

    @property
    def provider(self) -> str:
        return self._provider

    @property
    def device(self) -> str:
        return self._device

    @property
    def dimension(self) -> int:
        return self._known_dim

    def _ensure_client(self) -> EmbeddingClientProtocol:
        if self._client is not None:
            return self._client

        if self._provider.lower() not in {"huggingface", "sentence-transformers", "local", "transformers"}:
            raise ConfigurationError(
                f"Unsupported EMBEDDING_PROVIDER '{self._provider}'. Use 'huggingface'."
            )

        cache_key = (self._model, self._device, self._max_length)
        with _MODEL_CACHE_LOCK:
            cached = _MODEL_CACHE.get(cache_key)
            if cached is not None:
                self._client = cached
                return cached

            try:
                embedder = TransformersMeanPoolEmbedder(
                    model_name=self._model,
                    device=self._device,
                    max_length=self._max_length,
                    batch_size=self._batch_size,
                )
                _MODEL_CACHE[cache_key] = embedder
                self._client = embedder
                return embedder
            except (ImportError, OSError) as exc:
                raise EmbeddingServiceError(
                    f"PyTorch/Transformers embedding dependencies could not be imported ({exc}). "
                    "Ensure torch and transformers are installed via 'uv sync'."
                ) from exc
            except Exception as exc:
                raise EmbeddingServiceError(
                    f"Failed to download or initialize local embedding model '{self._model}': {exc}"
                ) from exc

    def _cache_key(self, text: str) -> str:
        return hashlib.sha256(f"{self._model}::{text}".encode("utf-8")).hexdigest()

    def _load_cache(self) -> Dict[str, List[float]]:
        if not self._cache_path or not self._cache_path.is_file():
            return {}
        try:
            data = json.loads(self._cache_path.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                return data
        except Exception as exc:
            logger.warning("Failed to load embedding cache %s: %s", self._cache_path, exc)
        return {}

    def _save_cache(self) -> None:
        if not self._cache_path:
            return
        try:
            self._cache_path.parent.mkdir(parents=True, exist_ok=True)
            if len(self._cache) > 5000:
                keys_to_keep = list(self._cache.keys())[-5000:]
                self._cache = {k: self._cache[k] for k in keys_to_keep}
            tmp_path = self._cache_path.with_suffix(".tmp")
            tmp_path.write_text(json.dumps(self._cache), encoding="utf-8")
            tmp_path.replace(self._cache_path)
        except Exception as exc:
            logger.warning("Failed to persist embedding cache: %s", exc)

    def _validate_dimension(self, vec: List[float]) -> None:
        if not vec:
            raise EmbeddingServiceError("Embedding model returned an empty vector.")
        if self._expected_dim is not None and len(vec) != self._expected_dim:
            raise EmbeddingServiceError(
                f"Unexpected embedding dimension for '{self._model}': "
                f"expected {self._expected_dim}, got {len(vec)}."
            )
        self._known_dim = len(vec)

    @retry(
        stop=stop_after_attempt(2),
        wait=wait_exponential(multiplier=1, min=1, max=4),
        retry=retry_if_exception_type((TimeoutError, ConnectionError, RuntimeError)),
        reraise=True,
    )
    def _embed_batch_with_retry(self, batch: List[str]) -> List[List[float]]:
        client = self._ensure_client()
        return client.embed_documents(batch)

    def embed_texts(self, texts: List[str]) -> List[List[float]]:
        """Embed a list of texts using SHA-256 cache lookup + batched local PyTorch inference."""
        if not texts:
            return []

        results: List[Optional[List[float]]] = [None] * len(texts)
        missing_indices: Dict[str, List[int]] = {}
        unique_missing_texts: List[str] = []
        unique_missing_keys: List[str] = []

        with self._lock:
            for idx, text in enumerate(texts):
                key = self._cache_key(text)
                cached = self._cache.get(key)
                if cached is not None and len(cached) > 0:
                    self._validate_dimension(cached)
                    results[idx] = cached
                else:
                    if key not in missing_indices:
                        missing_indices[key] = []
                        unique_missing_texts.append(text)
                        unique_missing_keys.append(key)
                    missing_indices[key].append(idx)

        cache_hits = len(texts) - sum(len(v) for v in missing_indices.values())
        if cache_hits:
            logger.info("Embedding cache hit for %d/%d chunks", cache_hits, len(texts))

        if unique_missing_texts:
            new_entries: Dict[str, List[float]] = {}
            for start in range(0, len(unique_missing_texts), self._batch_size):
                batch_texts = unique_missing_texts[start : start + self._batch_size]
                batch_keys = unique_missing_keys[start : start + self._batch_size]
                try:
                    vectors = self._embed_batch_with_retry(batch_texts)
                except (ConfigurationError, EmbeddingServiceError):
                    raise
                except Exception as exc:
                    raise EmbeddingServiceError(
                        f"Local embedding generation failed for model '{self._model}': {exc}"
                    ) from exc

                if len(vectors) != len(batch_texts):
                    raise EmbeddingServiceError(
                        f"Embedding count mismatch: expected {len(batch_texts)}, received {len(vectors)}."
                    )

                for key, vec in zip(batch_keys, vectors):
                    vec_list = [float(x) for x in vec]
                    self._validate_dimension(vec_list)
                    new_entries[key] = vec_list
                    for target_idx in missing_indices[key]:
                        results[target_idx] = vec_list

            with self._lock:
                self._cache.update(new_entries)
                self._save_cache()

        return [vec if vec is not None else [] for vec in results]

    def embed_query(self, query: str) -> List[float]:
        """Generate an L2-normalized embedding vector for a single search query."""
        if not query.strip():
            raise EmbeddingServiceError("Query text cannot be empty.", status_code=400)
        client = self._ensure_client()
        try:
            vec = [float(x) for x in client.embed_query(query)]
            self._validate_dimension(vec)
            return vec
        except (ConfigurationError, EmbeddingServiceError):
            raise
        except Exception as exc:
            raise EmbeddingServiceError(f"Failed to embed query: {exc}") from exc

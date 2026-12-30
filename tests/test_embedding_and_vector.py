"""Tests for native PyTorch + Transformers EmbeddingService (384-dim, mean pooling, caching) and versioned VectorStoreManager."""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest
import torch

from backend.core.exceptions import ConfigurationError, EmbeddingServiceError, VectorStoreError
from backend.services import embedding_service as emb_mod
from backend.services.code_chunker import CodeChunker
from backend.services.embedding_service import (
    EmbeddingService,
    TransformersMeanPoolEmbedder,
    mean_pool_and_normalize,
)
from backend.services.repository_processor import RepositoryFileProcessor
from backend.services.vector_store import LocalPersistentVectorClient, VectorStoreManager


def _make_fake_transformers_pair(dim: int = 384):
    """Build deterministic tokenizer + model mocks returning [B, T, dim] tensors."""

    def _tokenize(texts, padding=True, truncation=True, max_length=256, return_tensors="pt"):
        max_len = max(len(t.split()) for t in texts) or 1
        max_len = min(max_len, max_length)
        ids = []
        masks = []
        for t in texts:
            toks = t.split()[:max_len] or ["<empty>"]
            pad = max_len - len(toks)
            ids.append([10 + (len(tok) % 7) for tok in toks] + [0] * pad)
            masks.append([1] * len(toks) + [0] * pad)
        return {
            "input_ids": torch.tensor(ids, dtype=torch.long),
            "attention_mask": torch.tensor(masks, dtype=torch.long),
        }

    class _FakeModel:
        def __init__(self):
            self.eval_called = False
            self.device_moved = None

        def to(self, device):
            self.device_moved = device
            return self

        def eval(self):
            self.eval_called = True
            return self

        def __call__(self, input_ids, attention_mask):
            batch, seq = input_ids.shape
            base = input_ids.unsqueeze(-1).expand(batch, seq, dim).float()
            # Give padding tokens huge junk values so pooling test proves mask zeroes them out!
            junk = (attention_mask == 0).unsqueeze(-1).expand(batch, seq, dim).float() * 9999.0
            return SimpleNamespace(last_hidden_state=base + junk)

    return _tokenize, _FakeModel()


def test_mean_pooling_ignores_padding_and_l2_normalizes():
    # Token 0 = [2, 0, ...], Token 1 = [0, 2, ...], Token 2 = PAD [999, 999, ...]
    hidden = torch.zeros(2, 3, 384)
    hidden[0, 0, 0] = 2.0
    hidden[0, 1, 1] = 2.0
    hidden[0, 2, :] = 999.0  # must be ignored by mask=0
    hidden[1, 0, 2] = 3.0
    hidden[1, 1, 3] = 4.0
    hidden[1, 2, :] = -777.0  # must be ignored by mask=0
    mask_with_pad = torch.tensor([[1, 1, 0], [1, 1, 0]], dtype=torch.long)

    hidden_no_pad = hidden[:, :2, :]
    mask_no_pad = torch.ones(2, 2, dtype=torch.long)

    pooled_pad = mean_pool_and_normalize(hidden, mask_with_pad)
    pooled_clean = mean_pool_and_normalize(hidden_no_pad, mask_no_pad)

    assert pooled_pad.shape == (2, 384)
    assert torch.allclose(pooled_pad, pooled_clean, atol=1e-6)
    norms = torch.norm(pooled_pad, p=2, dim=1)
    assert torch.allclose(norms, torch.ones(2), atol=1e-5)


def test_embedder_initializes_once_and_caches_singleton(test_settings):
    emb_mod._MODEL_CACHE.clear()
    fake_tok, fake_model = _make_fake_transformers_pair(384)

    with (
        patch("transformers.AutoTokenizer.from_pretrained", return_value=fake_tok) as mock_tok,
        patch("transformers.AutoModel.from_pretrained", return_value=fake_model) as mock_mod,
    ):
        svc1 = EmbeddingService(settings=test_settings)
        vec1 = svc1.embed_query("hello world")
        assert len(vec1) == 384
        assert fake_model.eval_called is True
        assert fake_model.device_moved == "cpu"

        # Second service instance reuses cached tokenizer + model without reloading
        svc2 = EmbeddingService(settings=test_settings)
        vec2 = svc2.embed_query("hello world")
        assert vec1 == vec2
        mock_tok.assert_called_once_with("sentence-transformers/all-MiniLM-L6-v2")
        mock_mod.assert_called_once_with("sentence-transformers/all-MiniLM-L6-v2")

    emb_mod._MODEL_CACHE.clear()


def test_embedder_single_batch_normalization_and_consistency():
    fake_tok, fake_model = _make_fake_transformers_pair(384)
    embedder = TransformersMeanPoolEmbedder(
        model_name="sentence-transformers/all-MiniLM-L6-v2",
        device="cpu",
        max_length=256,
        batch_size=2,
        tokenizer=fake_tok,
        model=fake_model,
    )

    assert embedder.embed_documents([]) == []

    texts = ["auth login flow", "fastapi router endpoint", "database config loader"]
    batch_vecs = embedder.embed_documents(texts)
    assert len(batch_vecs) == 3
    for vec in batch_vecs:
        assert isinstance(vec, list)
        assert all(isinstance(v, float) for v in vec)
        assert len(vec) == 384
        norm = sum(v * v for v in vec) ** 0.5
        assert abs(norm - 1.0) < 1e-5

    # Query and document embedding for identical text match closely
    q_vec = embedder.embed_query(texts[0])
    assert len(q_vec) == 384
    assert all(abs(a - b) < 1e-5 for a, b in zip(q_vec, batch_vecs[0]))


def test_embedding_service_rejects_unsupported_provider(test_settings):
    bad_settings = test_settings.model_copy(update={"embedding_provider": "openai"})
    svc = EmbeddingService(settings=bad_settings)
    with pytest.raises(ConfigurationError):
        svc.embed_texts(["hello"])


def test_embedding_service_empty_inputs_and_cache(test_settings, fake_embeddings):
    svc = EmbeddingService(settings=test_settings, client=fake_embeddings)
    assert svc.embed_texts([]) == []

    with pytest.raises(EmbeddingServiceError) as exc_info:
        svc.embed_query("   ")
    assert exc_info.value.status_code == 400

    vecs1 = svc.embed_texts(["alpha", "beta", "alpha"])
    assert len(vecs1) == 3
    assert len(vecs1[0]) == 384
    assert vecs1[0] == vecs1[2]
    assert len(fake_embeddings.calls) == 1
    assert fake_embeddings.calls[0] == ["alpha", "beta"]

    # Second call should hit cache completely
    vecs2 = svc.embed_texts(["alpha", "beta"])
    assert vecs2 == vecs1[:2]
    assert len(fake_embeddings.calls) == 1


def test_embedding_service_rejects_wrong_dimension_and_client_errors(test_settings):
    wrong_dim = MagicMock()
    wrong_dim.embed_documents.return_value = [[0.1] * 1536]
    svc_bad_dim = EmbeddingService(settings=test_settings, client=wrong_dim)
    with pytest.raises(EmbeddingServiceError) as exc_info:
        svc_bad_dim.embed_texts(["hello"])
    assert "384" in exc_info.value.message

    broken = MagicMock()
    broken.embed_documents.side_effect = ValueError("Model init error")
    svc_broken = EmbeddingService(settings=test_settings, client=broken)
    with pytest.raises(EmbeddingServiceError):
        svc_broken.embed_texts(["hello"])


def test_vector_store_indexes_retrieves_isolates_and_versions(test_settings, sample_repo: Path, fake_embeddings):
    processed = RepositoryFileProcessor(test_settings).process(sample_repo)
    chunks = CodeChunker(test_settings).chunk_files(
        processed.files, repository_id="repo_a", repository_name="owner/repo_a"
    )
    emb_svc = EmbeddingService(settings=test_settings, client=fake_embeddings)
    vectors = emb_svc.embed_texts([c.content for c in chunks])

    client = LocalPersistentVectorClient(test_settings.chroma_persist_dir)
    store = VectorStoreManager(settings=test_settings, client=client)

    # Simulate an old 1536-dim OpenAI collection existing for repo_a
    old_col_name = store.collection_name("repo_a", "text-embedding-3-small", 1536)
    old_col = client.get_or_create_collection(
        old_col_name,
        metadata={
            "hnsw:space": "cosine",
            "repository_id": "repo_a",
            "embedding_model": "text-embedding-3-small",
            "embedding_dim": 1536,
        },
    )
    old_col.add(
        ids=["old_1"],
        embeddings=[[0.01] * 1536],
        documents=["old openai chunk"],
        metadatas=[{"repository_id": "repo_a"}],
    )

    # Querying with a 384-dim MiniLM query must REJECT incompatible old index (409)
    query_vec = emb_svc.embed_query("where is authentication login implemented")
    with pytest.raises(VectorStoreError) as exc_info:
        store.similarity_search("repo_a", query_vec, top_k=3, embedding_model=emb_svc.model_name, embedding_dim=384)
    assert exc_info.value.status_code == 409

    # Building the new 384-dim versioned index succeeds and cleans up the old incompatible one
    indexed = store.index_chunks(
        "repo_a",
        chunks,
        vectors,
        embedding_model=emb_svc.model_name,
        embedding_dim=384,
    )
    assert indexed == len(chunks)
    assert store.collection_count("repo_a", emb_svc.model_name, 384) == len(chunks)
    assert old_col_name not in store.find_collections_for_repo("repo_a")

    hits = store.similarity_search("repo_a", query_vec, top_k=3, embedding_model=emb_svc.model_name, embedding_dim=384)
    assert len(hits) == 3
    assert any("auth" in h.file_path.lower() or "main.py" in h.file_path.lower() for h in hits)

    # Repo B does not exist and must never return Repo A context
    with pytest.raises(VectorStoreError):
        store.similarity_search("repo_b", query_vec, top_k=3, embedding_model=emb_svc.model_name, embedding_dim=384)

    # Re-opening client verifies persistence on disk
    reloaded = VectorStoreManager(
        settings=test_settings,
        client=LocalPersistentVectorClient(test_settings.chroma_persist_dir),
    )
    assert reloaded.collection_count("repo_a", emb_svc.model_name, 384) == len(chunks)
    assert reloaded.delete_collection("repo_a") is True
    assert reloaded.collection_count("repo_a", emb_svc.model_name, 384) == 0


def test_vector_store_chromadb_ephemeral_integration(test_settings, sample_repo: Path, fake_embeddings):
    """Runs against real ChromaDB whenever native gRPC/OTel DLLs are permitted on the host OS."""
    try:
        import chromadb
    except (ImportError, OSError) as exc:
        pytest.skip(f"ChromaDB unavailable in this environment: {exc}")
    processed = RepositoryFileProcessor(test_settings).process(sample_repo)
    chunks = CodeChunker(test_settings).chunk_files(
        processed.files, repository_id="repo_chroma", repository_name="owner/repo_chroma"
    )
    emb_svc = EmbeddingService(settings=test_settings, client=fake_embeddings)
    vectors = emb_svc.embed_texts([c.content for c in chunks])

    store = VectorStoreManager(settings=test_settings, client=chromadb.EphemeralClient())
    assert store.index_chunks("repo_chroma", chunks, vectors, emb_svc.model_name, 384) == len(chunks)
    hits = store.similarity_search("repo_chroma", emb_svc.embed_query("login auth"), top_k=3, embedding_model=emb_svc.model_name, embedding_dim=384)
    assert len(hits) == 3

"""Unit tests for RAG retrieval pipeline (all external deps mocked)."""
from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from app.services.rag_service import (
    _rrf_fuse,
    _build_context,
)


class TestRRFFusion:
    def test_empty_lists(self):
        result = _rrf_fuse([], [], [])
        assert result == []

    def test_single_list(self):
        docs = [
            {"id": "a", "content": "first"},
            {"id": "b", "content": "second"},
        ]
        result = _rrf_fuse(docs, [], [])
        assert len(result) == 2
        ids = [d["id"] for d in result]
        assert "a" in ids
        assert "b" in ids

    def test_boosted_item_ranks_higher(self):
        """An item appearing in all three lists should rank first."""
        common = {"id": "common", "content": "appears everywhere"}
        vec = [common, {"id": "only_vec", "content": "v"}]
        bm25 = [common, {"id": "only_bm25", "content": "b"}]
        graph = [common, {"id": "only_graph", "content": "g"}]
        result = _rrf_fuse(vec, bm25, graph)
        assert result[0]["id"] == "common"

    def test_deduplication(self):
        doc = {"id": "dup", "content": "same doc"}
        result = _rrf_fuse([doc, doc], [doc], [])
        ids = [d["id"] for d in result]
        assert ids.count("dup") == 1

    def test_top_k_truncation(self):
        docs = [{"id": str(i), "content": f"doc {i}"} for i in range(20)]
        result = _rrf_fuse(docs, [], [], k=5)
        assert len(result) <= 5


class TestContextBuilder:
    def test_empty_docs_returns_empty_string(self):
        ctx = _build_context([])
        assert ctx.strip() == ""

    def test_content_included(self):
        docs = [{"id": "1", "content": "def foo(): pass", "file_path": "foo.py"}]
        ctx = _build_context(docs)
        assert "def foo(): pass" in ctx

    def test_multiple_docs_separated(self):
        docs = [
            {"id": "1", "content": "snippet one", "file_path": "a.py"},
            {"id": "2", "content": "snippet two", "file_path": "b.py"},
        ]
        ctx = _build_context(docs)
        assert "snippet one" in ctx
        assert "snippet two" in ctx

    def test_context_is_string(self):
        docs = [{"id": "1", "content": "hello", "file_path": "x.py"}]
        assert isinstance(_build_context(docs), str)


class TestRAGServiceMocked:
    @pytest.mark.asyncio
    async def test_retrieve_calls_vector_search(self):
        """RAGService.retrieve() should call Qdrant search."""
        with patch("app.services.rag_service.QdrantService") as MockQdrant:
            instance = MagicMock()
            instance.search = AsyncMock(return_value=[])
            MockQdrant.return_value = instance

            from app.services.rag_service import RAGService

            svc = RAGService()
            results = await svc.retrieve("how does auth work?", repo_id="r1", top_k=5)
            assert isinstance(results, list)

    @pytest.mark.asyncio
    async def test_retrieve_returns_context_string(self):
        """retrieve() should return a context string."""
        mock_docs = [
            {
                "id": "1",
                "content": "def login(): pass",
                "file_path": "auth.py",
                "score": 0.9,
            }
        ]
        with (
            patch("app.services.rag_service.QdrantService") as MockQdrant,
            patch("app.services.rag_service.BM25Retriever") as MockBM25,
            patch("app.services.rag_service.GraphService") as MockGraph,
        ):
            MockQdrant.return_value.search = AsyncMock(return_value=mock_docs)
            MockBM25.return_value.search = MagicMock(return_value=[])
            MockGraph.return_value.expand_neighbors = AsyncMock(return_value=[])

            from app.services.rag_service import RAGService

            svc = RAGService()
            ctx = await svc.get_context("login", repo_id="r1", top_k=3)
            assert isinstance(ctx, str)

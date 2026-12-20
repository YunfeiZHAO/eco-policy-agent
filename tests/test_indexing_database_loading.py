"""The database browser must not load/download an embedding model."""
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from langchain_chroma import Chroma

from schema_to_workforce.backend.app import app
from schema_to_workforce.backend.routes import databases
from schema_to_workforce.rag.database_manager import DatabaseManager
from schema_to_workforce.rag import embeddings


@pytest.fixture
def database_browser(tmp_path, monkeypatch):
    mgr = DatabaseManager(str(tmp_path / "databases"))
    config = mgr.create_database("populated")
    empty = mgr.create_database("empty")
    path = str(mgr.get_database_path(config.db_id) / "chroma_db")
    store = Chroma(collection_name=config.db_id, persist_directory=path, embedding_function=None)
    store._collection.add(
        ids=["a-1", "a-2", "b-1"], embeddings=[[1., 0.], [1., 0.], [0., 1.]],
        metadatas=[{"source": "a.pdf"}, {"source": "a.pdf"}, {"source": "b.pdf"}],
    )
    other = Chroma(collection_name="unrelated", persist_directory=path, embedding_function=None)
    other._collection.add(ids=["c-1"], embeddings=[[1., 1.]], metadatas=[{"source": "c.pdf"}])
    monkeypatch.setattr(databases, "get_db_manager", lambda: mgr)
    def no_pipeline(*args, **kwargs):
        pytest.fail("Browsing databases must not initialize a retrieval pipeline")
    monkeypatch.setattr(databases, "get_or_create_pipeline", no_pipeline)
    return TestClient(app), mgr, config, empty


def test_list_and_detail_read_persisted_sources_without_pipeline(database_browser):
    client, _, config, empty = database_browser
    response = client.get("/api/databases")
    assert response.status_code == 200
    counts = {row["db_id"]: row["document_count"] for row in response.json()}
    assert counts == {config.db_id: 2, empty.db_id: 0}
    assert client.get(f"/api/databases/{config.db_id}").json()["document_count"] == 2
    assert client.get("/api/databases/nonexistent").status_code == 404


def test_browsing_empty_database_does_not_create_index(database_browser):
    client, mgr, _, empty = database_browser
    path = mgr.get_database_path(empty.db_id) / "chroma_db" / "chroma.sqlite3"
    assert not path.exists()
    assert client.get(f"/api/databases/{empty.db_id}").json()["document_count"] == 0
    assert not path.exists()


def test_missing_collection_is_empty_without_creating_it(database_browser):
    client, mgr, _, empty = database_browser
    store = Chroma(collection_name="other", persist_directory=str(mgr.get_database_path(empty.db_id) / "chroma_db"), embedding_function=None)
    assert client.get(f"/api/databases/{empty.db_id}").json()["document_count"] == 0
    assert [c.name for c in store._client.list_collections()] == ["other"]


def test_embedding_uses_local_cache_without_network(monkeypatch):
    calls = []
    def load(**kwargs):
        calls.append(kwargs)
        assert kwargs["model_kwargs"]["local_files_only"] is True
        return SimpleNamespace(client=SimpleNamespace(get_sentence_embedding_dimension=lambda: 384))
    monkeypatch.setattr(embeddings, "_get_huggingface_embeddings", lambda: load)
    model = embeddings.EmbeddingModel()
    assert model.get_embedding_dim() == 384
    assert len(calls) == 1


def test_uncached_embedding_can_still_download(monkeypatch):
    calls = []
    def load(**kwargs):
        calls.append(kwargs)
        if kwargs["model_kwargs"].get("local_files_only"):
            raise OSError("No cached model files")
        return SimpleNamespace(client=SimpleNamespace(get_sentence_embedding_dimension=lambda: 384))
    monkeypatch.setattr(embeddings, "_get_huggingface_embeddings", lambda: load)
    assert embeddings.EmbeddingModel().get_embedding_dim() == 384
    assert len(calls) == 2
    assert "local_files_only" not in calls[1]["model_kwargs"]


def test_model_runtime_errors_are_not_retried_as_downloads(monkeypatch):
    def load(**kwargs):
        raise RuntimeError("Model execution error")
    monkeypatch.setattr(embeddings, "_get_huggingface_embeddings", lambda: load)
    with pytest.raises(RuntimeError, match="Model execution error"):
        embeddings.EmbeddingModel()

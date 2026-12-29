"""Test that the search index can be opened by several requests at once."""

from concurrent.futures import ThreadPoolExecutor

from app import rag


def test_simultaneous_requests_share_one_client(monkeypatch, tmp_path):
    monkeypatch.setattr(rag, "INDEX_DIR", tmp_path)
    rag.create_client.cache_clear()
    with ThreadPoolExecutor(max_workers=8) as pool:
        clients = list(pool.map(lambda _: rag.open_client(), range(8)))
    rag.create_client.cache_clear()
    assert all(client is clients[0] for client in clients)

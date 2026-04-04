"""ChromaDB vector store for literature embedding and semantic search."""

import chromadb

from config.settings import settings

_client: chromadb.PersistentClient | None = None


def get_client() -> chromadb.PersistentClient:
    global _client
    if _client is None:
        _client = chromadb.PersistentClient(path=settings.chroma_persist_dir)
    return _client


def get_collection(name: str = "literature") -> chromadb.Collection:
    client = get_client()
    return client.get_or_create_collection(
        name=name,
        metadata={"hnsw:space": "cosine"},
    )


def add_documents(
    documents: list[str],
    metadatas: list[dict],
    ids: list[str],
    collection_name: str = "literature",
) -> None:
    """Add documents to the vector store."""
    coll = get_collection(collection_name)
    # Filter out IDs that already exist
    existing = set(coll.get(ids=ids)["ids"]) if ids else set()
    new_docs, new_metas, new_ids = [], [], []
    for doc, meta, id_ in zip(documents, metadatas, ids):
        if id_ not in existing:
            new_docs.append(doc)
            new_metas.append(meta)
            new_ids.append(id_)

    if new_docs:
        coll.add(documents=new_docs, metadatas=new_metas, ids=new_ids)


def query(
    query_text: str,
    n_results: int = 5,
    collection_name: str = "literature",
    where: dict | None = None,
) -> dict:
    """Semantic search on the vector store."""
    coll = get_collection(collection_name)
    kwargs = {
        "query_texts": [query_text],
        "n_results": n_results,
    }
    if where:
        kwargs["where"] = where
    return coll.query(**kwargs)


def get_collection_stats(collection_name: str = "literature") -> dict:
    coll = get_collection(collection_name)
    return {"name": collection_name, "count": coll.count()}

import chromadb

from pathlib import Path
from config.paths import PROJECT_ROOT


class ChromaVectorStore:

    def __init__(self, collection_name, *, db_path):
        target = Path(db_path).resolve()
        runs = PROJECT_ROOT / "storage/rag"
        if (collection_name not in {"gte_base", "sk2_gte_base"} or target.name != "index"
                or target.parent.parent != runs or not target.is_dir()
                or any(p.is_symlink() or p.resolve() != p or (p.is_file() and p.stat().st_nlink > 1) for p in target.rglob("*"))):
            raise ValueError("Expected a private run index and GTE collection")

        self.client = chromadb.PersistentClient(
            path=str(target)
        )

        self.collection = self.client.get_or_create_collection(
            name=collection_name,
            embedding_function=None,
            configuration={
                "hnsw": {
                    "space": "cosine"
                }
            }
        )

    def add(self, embeddings, chunks):

        if len(embeddings) != len(chunks):
            raise ValueError(
                "Number of embeddings must match number of chunks."
            )

        self.collection.add(
            ids=[chunk["chunk_id"] for chunk in chunks],
            embeddings=embeddings,
            documents=[chunk["text"] for chunk in chunks],
            metadatas=[
                {
                    key: value
                    for key, value in chunk["metadata"].items()
                    if value is not None
                }
                for chunk in chunks
            ]
        )

    def count(self):
        return self.collection.count()

    def search(
        self,
        query_embedding,
        skill_id,
        component_id,
        top_k=5,
    ):

        results = self.collection.query(
            query_embeddings=[query_embedding],
            n_results=top_k,
            where={
                "$and": [
                    {"skill_id": skill_id},
                    {
                        "component_ids": {
                            "$contains": component_id
                        }
                    }
                ]
            },
            include=[
                "documents",
                "metadatas",
                "distances"
            ]
        )

        return [
            {
                "chunk_id": chunk_id,
                "score": 1 - distance,
                "text": text,
                "metadata": metadata
            }
            for chunk_id, distance, text, metadata in zip(
                results["ids"][0],
                results["distances"][0],
                results["documents"][0],
                results["metadatas"][0]
            )
        ]

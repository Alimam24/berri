from collections.abc import Sequence

from sentence_transformers import SentenceTransformer


class Embedder:

    def __init__(
        self,
        model_name: str = "thenlper/gte-base",
    ):
        if model_name != "thenlper/gte-base":
            raise ValueError("Only GTE base is supported")
        self.model = SentenceTransformer(model_name)

    def embed_query(self, text: str) -> list[float]:

        embedding = self.model.encode(
            text,
            normalize_embeddings=True,
        )

        return embedding.tolist()

    def embed_documents(
        self,
        texts: Sequence[str],
    ) -> list[list[float]]:

        embeddings = self.model.encode(
            texts,
            normalize_embeddings=True,
            show_progress_bar=True,
        )

        return embeddings.tolist()
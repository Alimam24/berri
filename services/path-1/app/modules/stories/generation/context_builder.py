class ContextBuilder:

    def build_chunks(
        self,
        retrieved_chunks: list[dict],
        expected_count: int = 3
    ) -> list[str]:

        if len(retrieved_chunks) != expected_count:
            raise ValueError(
                f"Expected exactly {expected_count} retrieved chunks."
            )

        if [chunk["rank"] for chunk in retrieved_chunks] != list(range(1, expected_count + 1)):
            raise ValueError(
                "Retrieved chunks must be in original rank order."
            )

        if len({chunk["chunk_id"] for chunk in retrieved_chunks}) != expected_count:
            raise ValueError("Retrieved chunks must have distinct IDs.")

        contexts = []

        for chunk in retrieved_chunks:

            if not chunk["text"].strip():
                raise ValueError(
                    f"Empty chunk: {chunk['chunk_id']}"
                )

            contexts.append(
                f"[Chunk {chunk['rank']}]\n"
                f"Chunk ID: {chunk['chunk_id']}\n"
                f"Content:\n{chunk['text']}"
            )

        return contexts

    def build(self, retrieved_chunks: list[dict]) -> str:

        return "\n\n".join(
            self.build_chunks(retrieved_chunks)
        )

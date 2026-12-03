"""Local embedding fallback via sentence-transformers (PRD §12.1).

Optional dependency — NOT installed by default (RAM-heavy). Used when
``EMBEDDING_PROVIDER=local`` for fully offline development.
"""

from __future__ import annotations

from collections.abc import Sequence

from app.core.errors import ProviderNotConfiguredError


class LocalEmbedder:
    """Multilingual local embedder; loads the model lazily on first use."""

    name = "local"
    dimensions: int = 384

    def __init__(self, model_name: str = "paraphrase-multilingual-MiniLM-L12-v2") -> None:
        self.model_name = model_name
        self._model = None

    @property
    def model(self):  # noqa: ANN201 - sentence-transformers type is optional
        if self._model is None:
            try:
                from sentence_transformers import SentenceTransformer
            except ImportError as exc:
                raise ProviderNotConfiguredError(
                    "Local embeddings require the optional package "
                    "`sentence-transformers`. Install it with: "
                    "pip install sentence-transformers"
                ) from exc
            self._model = SentenceTransformer(self.model_name)
            self.dimensions = int(self._model.get_sentence_embedding_dimension())
        return self._model

    def embed_documents(self, texts: Sequence[str]) -> list[list[float]]:
        vectors = self.model.encode(list(texts), normalize_embeddings=True)
        return [list(map(float, v)) for v in vectors]

    def embed_query(self, text: str) -> list[float]:
        return self.embed_documents([text])[0]

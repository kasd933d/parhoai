"""QA seeding: create a ready document for the manual-QA account (§18.5).

Uses the real ingestion pipeline against the local dev DB; only the embedder
is replaced with a deterministic local one (no network, no API key) — test
data only, never app code.
"""

from __future__ import annotations

import hashlib
import sys

sys.path.insert(0, ".")

import app.services.document_service as ds  # noqa: E402
from app.services import auth_service, document_service  # noqa: E402
from tests.fixtures import pdf_factory  # noqa: E402


class QaEmbedder:
    """Deterministic hash-based embedder for offline QA seeding."""

    name = "qa"
    dimensions = 8

    @staticmethod
    def _vec(text: str) -> list[float]:
        digest = hashlib.sha256(text.encode("utf-8")).digest()
        return [b / 255.0 for b in digest[: QaEmbedder.dimensions]]

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        return [self._vec(t) for t in texts]

    def embed_query(self, text: str) -> list[float]:
        return self._vec(text)


def main() -> int:
    ds.get_embedder = lambda: QaEmbedder()  # type: ignore[assignment]

    user = auth_service.login("qa.manual@example.com", "Study2026")

    text = (
        "Photosynthesis Study Notes\n"
        "Photosynthesis is the process plants use to convert sunlight, water and "
        "carbon dioxide into glucose and oxygen. It happens in the chloroplasts. "
        "The light-dependent reactions occur in the thylakoid membrane and produce "
        "ATP and NADPH. The Calvin cycle takes place in the stroma and fixes carbon "
        "dioxide into glucose. Cellular respiration releases energy from glucose in "
        "the mitochondria. An ecosystem includes living organisms and their "
        "environment, with food chains showing energy flow between producers and "
        "consumers. "
    ) * 6

    data = pdf_factory.text_pdf([text, text, text])
    doc = document_service.ingest_pdf(user.id, "qa_seed_notes.pdf", data)
    print(f"seeded document {doc.id} status={doc.status} pages={doc.page_count}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

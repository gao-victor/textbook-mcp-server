"""
Pinecone vector store — chunking, embedding, upsert, and semantic search.

Each textbook lives in its own Pinecone namespace ("textbook_{id}"), so the
ANN search is fully partitioned and never scans other textbooks.

Embedding model : text-embedding-3-small  (1536-dim, OpenAI)
Pinecone index  : PINECONE_INDEX_NAME env var (default "textbook-storage")
"""

import os

from openai import AsyncOpenAI
from pinecone import Pinecone, ServerlessSpec

# ── Config ────────────────────────────────────────────────────────────────────

_PINECONE_API_KEY = os.getenv("PINECONE_API_KEY", "")
_OPENAI_API_KEY = os.getenv("OPENAI_API_KEY", "")
_INDEX_NAME = os.getenv("PINECONE_INDEX_NAME", "textbook-storage")

_EMBED_MODEL = "text-embedding-3-small"
_EMBED_DIM = 1024  # matches the existing Pinecone index dimension

# Chunk size in characters (~200 tokens).  Small enough to target specific
# passages; large enough to preserve sentence context around a theorem/proof.
_CHUNK_SIZE = 800
_CHUNK_OVERLAP = 150

# Pinecone upsert / OpenAI embed batch size
_BATCH_SIZE = 100

# ── Lazy singletons ───────────────────────────────────────────────────────────

_pc: Pinecone | None = None
_openai_client: AsyncOpenAI | None = None


def _get_pinecone() -> Pinecone:
    global _pc
    if _pc is None:
        _pc = Pinecone(api_key=_PINECONE_API_KEY)
    return _pc


def _get_openai() -> AsyncOpenAI:
    global _openai_client
    if _openai_client is None:
        _openai_client = AsyncOpenAI(api_key=_OPENAI_API_KEY)
    return _openai_client


# ── Index setup ───────────────────────────────────────────────────────────────


async def ensure_index() -> None:
    """Create the Pinecone index if it does not already exist."""
    pc = _get_pinecone()
    existing_names = [idx.name for idx in pc.list_indexes()]
    if _INDEX_NAME not in existing_names:
        pc.create_index(
            name=_INDEX_NAME,
            dimension=_EMBED_DIM,
            metric="cosine",
            spec=ServerlessSpec(cloud="aws", region="us-east-1"),
        )


# ── Chunking ──────────────────────────────────────────────────────────────────


def _chunk_text(text: str) -> list[str]:
    """
    Split text into overlapping fixed-size character chunks.

    Overlap ensures a sentence that straddles a boundary appears in at least
    one chunk with enough surrounding context to be meaningful.
    """
    chunks: list[str] = []
    start = 0
    while start < len(text):
        end = start + _CHUNK_SIZE
        chunks.append(text[start:end])
        if end >= len(text):
            break
        start = end - _CHUNK_OVERLAP
    return chunks


# ── Write path ────────────────────────────────────────────────────────────────


async def upsert_page_chunks(textbook_id: int, pages_data: list[dict]) -> int:
    """
    Chunk and embed page text, then upsert vectors into Pinecone.

    Each vector carries metadata:
        page_number  — textbook page number (the user-facing number, not PDF index)
        chunk_text   — raw text of the chunk (returned in search results)
        chunk_index  — position of this chunk within its page

    Args:
        textbook_id: The textbook's DB id.
        pages_data:  List of dicts with at least {page_number, text_content}.

    Returns:
        Total number of vectors upserted.
    """
    pc = _get_pinecone()
    openai = _get_openai()
    index = pc.Index(_INDEX_NAME)
    namespace = f"textbook_{textbook_id}"

    # ── Build (id, text, metadata) triples for all chunks ─────────────────────
    all_chunks: list[tuple[str, str, dict]] = []
    for page in pages_data:
        text = (page.get("text_content") or "").strip()
        if not text:
            continue
        for i, chunk in enumerate(_chunk_text(text)):
            vector_id = f"tb{textbook_id}_p{page['page_number']}_c{i}"
            all_chunks.append(
                (
                    vector_id,
                    chunk,
                    {
                        "page_number": page["page_number"],
                        "chunk_text": chunk,
                        "chunk_index": i,
                    },
                )
            )

    if not all_chunks:
        return 0

    # ── Embed + upsert in batches ──────────────────────────────────────────────
    total_upserted = 0
    for batch_start in range(0, len(all_chunks), _BATCH_SIZE):
        batch = all_chunks[batch_start : batch_start + _BATCH_SIZE]
        texts = [item[1] for item in batch]

        embed_response = await openai.embeddings.create(
            model=_EMBED_MODEL, input=texts, dimensions=_EMBED_DIM
        )
        embeddings = [e.embedding for e in embed_response.data]

        vectors = [
            {"id": batch[i][0], "values": embeddings[i], "metadata": batch[i][2]}
            for i in range(len(batch))
        ]
        index.upsert(vectors=vectors, namespace=namespace)
        total_upserted += len(vectors)

    return total_upserted


# ── Read path ─────────────────────────────────────────────────────────────────


async def query_content(
    textbook_id: int, query: str, top_k: int
) -> list[dict]:
    """
    Embed *query* and return the top_k most semantically similar chunks.

    Returns a list of dicts:
        page_number  — textbook page number (user-facing)
        chunk_text   — the matched passage
        score        — cosine similarity score (0–1, higher is better)
    """
    pc = _get_pinecone()
    openai = _get_openai()
    index = pc.Index(_INDEX_NAME)
    namespace = f"textbook_{textbook_id}"

    embed_response = await openai.embeddings.create(
        model=_EMBED_MODEL, input=[query], dimensions=_EMBED_DIM
    )
    query_vector = embed_response.data[0].embedding

    results = index.query(
        vector=query_vector,
        top_k=top_k,
        namespace=namespace,
        include_metadata=True,
    )

    return [
        {
            "page_number": int(match.metadata["page_number"]),
            "chunk_text": match.metadata["chunk_text"],
            "score": round(match.score, 4),
        }
        for match in results.matches
        if match.metadata
    ]

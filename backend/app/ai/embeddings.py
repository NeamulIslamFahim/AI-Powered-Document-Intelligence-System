import math
from functools import lru_cache

from app.config import settings

EMBEDDING_CHUNK_SIZE = 1_500
EMBEDDING_BATCH_SIZE = 64


def chunk_text(parts: list[str]) -> list[str]:
    chunks = []
    current = []
    current_size = 0
    for part in parts:
        remaining = part.strip()
        while remaining:
            available = EMBEDDING_CHUNK_SIZE - current_size
            segment, remaining = remaining[:available], remaining[available:]
            current.append(segment)
            current_size += len(segment) + 1
            if current_size >= EMBEDDING_CHUNK_SIZE:
                chunks.append("\n".join(current))
                current, current_size = [], 0
    if current:
        chunks.append("\n".join(current))
    return chunks


@lru_cache(maxsize=1)
def _embedding_model():
    try:
        from fastembed import TextEmbedding

        return TextEmbedding(model_name=settings.embedding_model)
    except Exception as exc:
        raise RuntimeError(
            "The local embedding model could not be loaded. Check the model cache and network access for its first download."
        ) from exc


def _embed_batch(texts: list[str]) -> list[list[float]]:
    vectors = []
    try:
        for vector in _embedding_model().embed(texts, batch_size=EMBEDDING_BATCH_SIZE):
            values = [float(value) for value in vector]
            if len(values) != settings.embedding_dimensions or any(not math.isfinite(value) for value in values):
                raise RuntimeError("The local embedding model returned a vector with an invalid shape.")
            vectors.append(values)
    except RuntimeError:
        raise
    except Exception as exc:
        raise RuntimeError("The local embedding model failed to create embeddings.") from exc
    return vectors


async def embed_texts(texts: list[str]) -> list[list[float]]:
    import asyncio

    vectors = []
    for start in range(0, len(texts), EMBEDDING_BATCH_SIZE):
        vectors.extend(await asyncio.to_thread(_embed_batch, texts[start:start + EMBEDDING_BATCH_SIZE]))
    return vectors

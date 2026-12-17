import time
import uuid
from collections.abc import Sequence
from dataclasses import dataclass

from sqlalchemy import exists, select
from sqlalchemy.orm import Session, aliased

from app.models import (
    DEFAULT_EMBEDDING_SPACE_ID,
    Document,
    DocumentChunk,
    DocumentVersion,
    EmbeddingSpace,
)
from app.providers.base import EmbeddingProvider


def embed_batches(
    provider: EmbeddingProvider,
    texts: Sequence[str],
    max_chars: int = 8000,
    pace_seconds: float = 0.25,
    usage: dict | None = None,
) -> list[list[float]]:
    vectors = []
    batch = []
    batch_chars = 0

    def flush() -> None:
        nonlocal batch, batch_chars
        if batch:
            vectors.extend(provider.embed(batch))
            if usage is not None:
                reported = getattr(provider, "last_usage", {})
                tokens = reported.get("total_tokens")
                if tokens is None:
                    tokens = reported.get("prompt_tokens")
                if tokens is None:
                    usage["complete"] = False
                else:
                    usage["tokens"] = usage.get("tokens", 0) + int(tokens)
            batch = []
            batch_chars = 0

    for text in texts:
        if batch and (len(batch) == 10 or batch_chars + len(text) > max_chars):
            flush()
            time.sleep(pace_seconds)
        batch.append(text)
        batch_chars += len(text)
    flush()
    return vectors


def version_filter(space: EmbeddingSpace | None):
    if not space or space.status == "active":
        return Document.current_version == DocumentVersion.version
    newer = aliased(DocumentVersion)
    return (DocumentVersion.status == "ready") & ~exists(
        select(newer.id).where(
            newer.document_id == DocumentVersion.document_id,
            newer.embedding_space_id == DocumentVersion.embedding_space_id,
            newer.status == "ready",
            newer.version > DocumentVersion.version,
        )
    )


def similarity_search(
    session: Session,
    kb_ids: Sequence[uuid.UUID],
    query_vector: Sequence[float],
    limit: int = 8,
    space: EmbeddingSpace | None = None,
) -> list[tuple[DocumentChunk, float]]:
    if not kb_ids:
        return []
    generation = space.generation if space else 1
    space_id = space.id if space else DEFAULT_EMBEDDING_SPACE_ID
    distance = DocumentChunk.embedding.cosine_distance(list(query_vector)).label("distance")
    statement = (
        select(DocumentChunk, distance)
        .join(DocumentVersion, DocumentChunk.document_version_id == DocumentVersion.id)
        .join(Document, DocumentVersion.document_id == Document.id)
        .where(
            DocumentChunk.kb_id.in_(kb_ids),
            DocumentChunk.embedding_generation == generation,
            DocumentChunk.embedding_space_id == space_id,
            Document.enabled.is_(True),
            Document.status == "ready",
            version_filter(space),
        )
        .order_by(distance)
        .limit(limit)
    )
    return [(chunk, float(score)) for chunk, score in session.execute(statement).all()]


@dataclass(frozen=True)
class Candidate:
    chunk: DocumentChunk
    document_id: uuid.UUID
    distance: float

    @property
    def similarity(self) -> float:
        return 1.0 - self.distance


@dataclass(frozen=True)
class RetrievalTrace:
    candidates: list[Candidate]
    selected: list[Candidate]
    threshold: float
    duplicate_chunk_ids: frozenset[uuid.UUID]


def select_candidates(
    candidates: Sequence[Candidate], threshold: float, top_k: int
) -> RetrievalTrace:
    selected = []
    duplicate_chunk_ids = set()
    seen = set()
    for candidate in candidates:
        if candidate.similarity < threshold:
            continue
        key = (candidate.document_id, tuple(candidate.chunk.heading_path))
        if key in seen:
            duplicate_chunk_ids.add(candidate.chunk.id)
            continue
        seen.add(key)
        if len(selected) < top_k:
            selected.append(candidate)
    return RetrievalTrace(list(candidates), selected, threshold, frozenset(duplicate_chunk_ids))


def retrieve_with_trace(
    session: Session,
    kb_ids: Sequence[uuid.UUID],
    query_vector: Sequence[float],
    candidate_limit: int = 20,
    top_k: int = 8,
    threshold: float | None = None,
    space: EmbeddingSpace | None = None,
) -> RetrievalTrace:
    threshold = space.similarity_threshold if space and threshold is None else threshold or 0.0
    if not kb_ids:
        return RetrievalTrace([], [], threshold, frozenset())
    generation = space.generation if space else 1
    space_id = space.id if space else DEFAULT_EMBEDDING_SPACE_ID
    distance = DocumentChunk.embedding.cosine_distance(list(query_vector)).label("distance")
    statement = (
        select(DocumentChunk, Document.id, distance)
        .join(DocumentVersion, DocumentChunk.document_version_id == DocumentVersion.id)
        .join(Document, DocumentVersion.document_id == Document.id)
        .where(
            DocumentChunk.kb_id.in_(kb_ids),
            DocumentChunk.embedding_generation == generation,
            DocumentChunk.embedding_space_id == space_id,
            Document.enabled.is_(True),
            Document.status == "ready",
            version_filter(space),
        )
        .order_by(distance, DocumentChunk.id)
        .limit(candidate_limit)
    )
    candidates = [
        Candidate(chunk, document_id, float(score))
        for chunk, document_id, score in session.execute(statement).all()
    ]
    return select_candidates(candidates, threshold, top_k)


def retrieve(
    session: Session,
    kb_ids: Sequence[uuid.UUID],
    query_vector: Sequence[float],
    candidate_limit: int = 20,
    top_k: int = 8,
    threshold: float | None = None,
    space: EmbeddingSpace | None = None,
) -> list[Candidate]:
    return retrieve_with_trace(
        session,
        kb_ids,
        query_vector,
        candidate_limit,
        top_k,
        threshold,
        space,
    ).selected

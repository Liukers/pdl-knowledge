import hashlib
import uuid
from collections.abc import Sequence

from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.ingestion.chunker import Chunk
from app.models import DEFAULT_EMBEDDING_SPACE_ID, DocumentChunk, EmbeddingSpace


def persist_parsed_chunks(
    session: Session,
    version_id: uuid.UUID,
    kb_id: uuid.UUID,
    chunks: Sequence[Chunk],
    embeddings: Sequence[Sequence[float]],
    space: EmbeddingSpace | None = None,
) -> None:
    for chunk, embedding in zip(chunks, embeddings, strict=True):
        session.execute(
            insert(DocumentChunk)
            .values(
                id=uuid.uuid5(
                    uuid.NAMESPACE_URL, f"{version_id}:{chunk.index}:{chunk.content_hash}"
                ),
                document_version_id=version_id,
                kb_id=kb_id,
                embedding_space_id=space.id if space else DEFAULT_EMBEDDING_SPACE_ID,
                embedding_generation=space.generation if space else 1,
                chunk_index=chunk.index,
                heading_path=list(chunk.heading_path),
                content=chunk.content,
                content_hash=hashlib.sha256(chunk.content.encode("utf-8")).hexdigest(),
                token_count=chunk.token_count,
                embedding=embedding,
                source_positions=[
                    {"start": start, "end": end} for start, end in chunk.source_positions
                ],
            )
            .on_conflict_do_nothing(constraint="uq_document_chunk_idempotency")
        )

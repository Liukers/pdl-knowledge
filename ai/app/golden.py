import hashlib
import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Document, DocumentChunk, DocumentVersion


def bind_expected_chunks(
    session: Session,
    document_id: uuid.UUID,
    cases: list[dict],
    space_id: uuid.UUID | None = None,
) -> dict[str, list[str]]:
    document = session.get(Document, document_id)
    version_query = select(DocumentVersion).where(DocumentVersion.document_id == document_id)
    if space_id:
        version_query = version_query.where(
            DocumentVersion.embedding_space_id == space_id, DocumentVersion.status == "ready"
        )
    else:
        version_query = version_query.where(DocumentVersion.version == document.current_version)
    version = session.scalar(version_query.order_by(DocumentVersion.version.desc()).limit(1))
    if not version:
        raise ValueError("目标向量空间没有可用文档版本")
    chunks = session.scalars(
        select(DocumentChunk).where(DocumentChunk.document_version_id == version.id)
    ).all()
    bindings = {}
    for case in cases:
        if not case["answerable"]:
            bindings[case["id"]] = []
            continue
        assert hashlib.sha256(case["source_text"].encode()).hexdigest() == case["content_hash"]
        matches = [str(chunk.id) for chunk in chunks if case["source_text"] in chunk.content]
        if not matches:
            raise ValueError(f"无法绑定 {case['id']}")
        bindings[case["id"]] = matches
    return bindings

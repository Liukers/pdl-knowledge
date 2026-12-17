import uuid

from fastapi import Depends
from sqlalchemy import select

from app.chat import db_session
from app.config import get_settings
from app.documents import app, require_service_token
from app.errors import APIError
from app.models import Citation, Conversation, Document, DocumentChunk, DocumentVersion, Message


def citation_state(session, citation_id):
    citation = session.get(Citation, citation_id)
    if not citation:
        raise APIError(404, "NOT_FOUND", "引用不存在")
    message = session.get(Message, citation.message_id)
    conversation = session.get(Conversation, message.conversation_id)
    chunk = session.get(DocumentChunk, citation.chunk_id)
    if not chunk:
        user_message = session.scalar(
            select(Message)
            .where(Message.conversation_id == conversation.id, Message.role == "user")
            .order_by(Message.created_at.desc())
        )
        kb_id = (
            user_message.authorized_kb_ids[0]
            if user_message and user_message.authorized_kb_ids
            else None
        )
        return citation, conversation, kb_id, False, None
    version = session.get(DocumentVersion, chunk.document_version_id)
    document = session.get(Document, version.document_id)
    accessible = document.enabled and document.status == "ready" and version.status == "ready"
    return citation, conversation, str(chunk.kb_id), accessible, chunk


@app.get("/internal/citations/{citation_id}", dependencies=[Depends(require_service_token)])
def citation_metadata(citation_id: uuid.UUID):
    with db_session(get_settings()) as session:
        _, conversation, kb_id, accessible, _ = citation_state(session, citation_id)
        return {
            "id": str(citation_id),
            "user_id": conversation.user_id,
            "kb_id": kb_id,
            "accessible": accessible,
        }


@app.get("/internal/citations/{citation_id}/content", dependencies=[Depends(require_service_token)])
def citation_content(citation_id: uuid.UUID):
    with db_session(get_settings()) as session:
        citation, _, _, accessible, chunk = citation_state(session, citation_id)
        if not accessible:
            raise APIError(404, "NOT_FOUND", "来源已不可访问")
        version = session.get(DocumentVersion, chunk.document_version_id)
        document = session.get(Document, version.document_id)
        return {
            "accessible": True,
            "filename": version.filename or document.filename,
            "document_id": str(document.id),
            "current_version": document.current_version,
            "document_version": version.version,
            "heading_path": chunk.heading_path,
            "snippet": citation.snippet,
            "content": chunk.content,
        }

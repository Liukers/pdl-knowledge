import uuid

from fastapi import Depends
from pydantic import BaseModel, Field
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.documents import app, require_service_token
from app.errors import APIError
from app.models import Citation, Conversation, Document, DocumentChunk, DocumentVersion, Message


def session_for():
    return Session(create_engine(get_settings().pg_dsn))


class ConversationCreate(BaseModel):
    user_id: int
    title: str = Field(default="", max_length=512)


class MessageCreate(BaseModel):
    user_id: int
    role: str = "user"
    original_question: str = ""
    content: str = ""
    authorized_kb_ids: list[uuid.UUID] = Field(default_factory=list)


def conversation_response(item):
    return {
        "id": str(item.id),
        "user_id": item.user_id,
        "title": item.title,
        "created_at": item.created_at.isoformat(),
        "last_message_at": item.last_message_at.isoformat() if item.last_message_at else None,
    }


def message_response(item):
    return {
        "id": str(item.id),
        "conversation_id": str(item.conversation_id),
        "role": item.role,
        "original_question": item.original_question,
        "rewritten_question": item.rewritten_question,
        "authorized_kb_ids": item.authorized_kb_ids,
        "content": item.content,
        "outcome": item.outcome,
        "request_id": item.request_id,
        "model": item.model,
        "created_at": item.created_at.isoformat(),
    }


@app.post("/internal/conversations", dependencies=[Depends(require_service_token)])
def create_conversation(payload: ConversationCreate):
    with session_for() as session:
        item = Conversation(id=uuid.uuid4(), user_id=payload.user_id, title=payload.title)
        session.add(item)
        session.commit()
        return conversation_response(item)


@app.get("/internal/conversations", dependencies=[Depends(require_service_token)])
def list_conversations(user_id: int):
    with session_for() as session:
        items = session.scalars(
            select(Conversation)
            .where(Conversation.user_id == user_id)
            .order_by(Conversation.created_at.desc())
        ).all()
        return {"items": [conversation_response(item) for item in items]}


def owned_conversation(session, conversation_id, user_id=None):
    item = session.get(Conversation, conversation_id)
    if not item:
        raise APIError(404, "NOT_FOUND", "会话不存在")
    if user_id is not None and item.user_id != user_id:
        raise APIError(403, "FORBIDDEN", "会话不属于当前用户")
    return item


@app.get("/internal/conversations/{conversation_id}", dependencies=[Depends(require_service_token)])
def get_conversation(conversation_id: uuid.UUID):
    with session_for() as session:
        return conversation_response(owned_conversation(session, conversation_id))


@app.get(
    "/internal/conversations/{conversation_id}/messages",
    dependencies=[Depends(require_service_token)],
)
def get_messages(conversation_id: uuid.UUID, user_id: int):
    with session_for() as session:
        owned_conversation(session, conversation_id, user_id)
        items = session.scalars(
            select(Message)
            .where(Message.conversation_id == conversation_id)
            .order_by(Message.created_at, Message.id)
        ).all()
        return {"items": [message_response(item) for item in items]}


@app.get(
    "/internal/conversations/{conversation_id}/export",
    dependencies=[Depends(require_service_token)],
)
def export_conversation(conversation_id: uuid.UUID, user_id: int):
    with session_for() as session:
        conversation = owned_conversation(session, conversation_id, user_id)
        messages = session.scalars(
            select(Message)
            .where(Message.conversation_id == conversation_id)
            .order_by(Message.created_at, Message.id)
        ).all()
        exported_messages = []
        for message in messages:
            citations = []
            if message.role == "assistant":
                for citation in session.scalars(
                    select(Citation)
                    .where(Citation.message_id == message.id)
                    .order_by(Citation.ordinal)
                ).all():
                    chunk = session.get(DocumentChunk, citation.chunk_id)
                    version = (
                        session.get(DocumentVersion, chunk.document_version_id) if chunk else None
                    )
                    document = session.get(Document, version.document_id) if version else None
                    accessible = bool(
                        chunk
                        and version
                        and document
                        and document.enabled
                        and document.status == "ready"
                        and version.status == "ready"
                    )
                    citations.append(
                        {
                            "id": str(citation.id),
                            "ordinal": citation.ordinal,
                            "kb_id": str(chunk.kb_id) if chunk else None,
                            "filename": document.filename if document else None,
                            "heading_path": chunk.heading_path if chunk else [],
                            "snippet": citation.snippet,
                            "accessible": accessible,
                        }
                    )
            exported_messages.append({**message_response(message), "citations": citations})
        return {**conversation_response(conversation), "messages": exported_messages}


@app.post(
    "/internal/conversations/{conversation_id}/messages",
    dependencies=[Depends(require_service_token)],
)
def create_message(conversation_id: uuid.UUID, payload: MessageCreate):
    with session_for() as session:
        conversation = owned_conversation(session, conversation_id, payload.user_id)
        item = Message(
            id=uuid.uuid4(),
            conversation_id=conversation_id,
            role=payload.role,
            original_question=payload.original_question,
            content=payload.content,
            authorized_kb_ids=[str(value) for value in payload.authorized_kb_ids],
        )
        session.add(item)
        conversation.last_message_at = item.created_at
        session.commit()
        return message_response(item)

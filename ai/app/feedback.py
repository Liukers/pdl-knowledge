import hashlib
import json
import uuid

from fastapi import Depends
from pydantic import BaseModel, Field
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.errors import APIError
from app.main import app
from app.models import (
    Citation,
    Conversation,
    Document,
    DocumentChunk,
    DocumentVersion,
    EvaluationDataset,
    Message,
    MessageFeedback,
)
from app.security import require_service_token


class FeedbackRequest(BaseModel):
    user_id: int
    value: str


class FeedbackGoldenRequest(BaseModel):
    user_id: int
    dataset_id: uuid.UUID
    version: str = Field(min_length=1, max_length=128)
    answerable: bool
    document_id: uuid.UUID | None = None
    source_text: str = Field(default="", max_length=20000)
    heading_path: list[str] = Field(default_factory=list, max_length=32)


def question_for(session: Session, message: Message) -> Message:
    question = session.scalar(
        select(Message)
        .where(
            Message.conversation_id == message.conversation_id,
            Message.role == "user",
            Message.created_at <= message.created_at,
        )
        .order_by(Message.created_at.desc())
        .limit(1)
    )
    if not question:
        raise APIError(404, "NOT_FOUND", "反馈对应的用户问题不存在")
    return question


def golden_links(session: Session) -> dict[str, dict]:
    links = {}
    for dataset in session.scalars(select(EvaluationDataset)).all():
        for case in dataset.cases:
            message_id = case.get("source_message_id")
            if message_id:
                links[str(message_id)] = {
                    "dataset_id": str(dataset.id),
                    "dataset_version": dataset.version,
                    "case_id": case["id"],
                }
    return links


def feedback_detail(session: Session, message_id: uuid.UUID) -> tuple:
    feedback = session.scalar(
        select(MessageFeedback).where(MessageFeedback.message_id == message_id)
    )
    message = session.get(Message, message_id)
    if not feedback or not message or message.role != "assistant":
        raise APIError(404, "NOT_FOUND", "反馈消息不存在")
    question = question_for(session, message)
    conversation = session.get(Conversation, message.conversation_id)
    citations = []
    for citation in session.scalars(
        select(Citation).where(Citation.message_id == message.id).order_by(Citation.ordinal)
    ).all():
        chunk = session.get(DocumentChunk, citation.chunk_id)
        version = session.get(DocumentVersion, chunk.document_version_id) if chunk else None
        document = session.get(Document, version.document_id) if version else None
        accessible = bool(
            chunk
            and version
            and document
            and document.enabled
            and document.status == "ready"
            and version.status == "ready"
        )
        item = {
            "id": str(citation.id),
            "ordinal": citation.ordinal,
            "accessible": accessible,
            "snippet": citation.snippet,
        }
        if accessible:
            item.update(
                {
                    "document_id": str(document.id),
                    "kb_id": str(chunk.kb_id),
                    "filename": document.filename,
                    "heading_path": chunk.heading_path,
                    "content": chunk.content,
                }
            )
        citations.append(item)
    return feedback, message, question, conversation, citations


@app.put(
    "/internal/messages/{message_id}/feedback",
    dependencies=[Depends(require_service_token)],
)
def put_feedback(message_id: uuid.UUID, payload: FeedbackRequest):
    if payload.value not in ("helpful", "not_helpful"):
        raise APIError(400, "VALIDATION_FAILED", "反馈值无效")
    settings = get_settings()
    with Session(create_engine(settings.pg_dsn)) as session:
        message = session.get(Message, message_id)
        if not message:
            raise APIError(404, "NOT_FOUND", "消息不存在")
        conversation = session.get(Conversation, message.conversation_id)
        if not conversation or conversation.user_id != payload.user_id:
            raise APIError(403, "FORBIDDEN", "只能反馈本人消息")
        if message.role != "assistant":
            raise APIError(400, "VALIDATION_FAILED", "只能反馈助手消息")
        feedback = session.scalar(
            select(MessageFeedback).where(
                MessageFeedback.message_id == message_id,
                MessageFeedback.user_id == payload.user_id,
            )
        )
        if not feedback:
            feedback = MessageFeedback(
                id=uuid.uuid4(), message_id=message_id, user_id=payload.user_id
            )
            session.add(feedback)
        feedback.value = payload.value
        session.commit()
        return {"message_id": str(message_id), "value": feedback.value}


@app.get("/internal/feedback", dependencies=[Depends(require_service_token)])
def list_feedback(
    value: str = "not_helpful",
    status: str = "",
    page: int = 1,
    page_size: int = 50,
):
    if value not in ("helpful", "not_helpful"):
        raise APIError(400, "VALIDATION_FAILED", "反馈筛选值无效")
    if status not in ("", "pending", "added"):
        raise APIError(400, "VALIDATION_FAILED", "反馈处理状态无效")
    page = max(1, page)
    page_size = min(100, max(1, page_size))
    with Session(create_engine(get_settings().pg_dsn)) as session:
        links = golden_links(session)
        rows = session.scalars(
            select(MessageFeedback)
            .where(MessageFeedback.value == value)
            .order_by(MessageFeedback.updated_at.desc())
        ).all()
        items = []
        for feedback in rows:
            message = session.get(Message, feedback.message_id)
            if not message:
                continue
            linked = links.get(str(message.id))
            if status == "pending" and linked or status == "added" and not linked:
                continue
            question = question_for(session, message)
            items.append(
                {
                    "message_id": str(message.id),
                    "request_id": message.request_id,
                    "question": question.original_question or question.content,
                    "model": message.model,
                    "value": feedback.value,
                    "status": "added" if linked else "pending",
                    **(linked or {}),
                    "created_at": feedback.updated_at.isoformat(),
                }
            )
        start = (page - 1) * page_size
        return {
            "items": items[start : start + page_size],
            "total": len(items),
            "page": page,
            "page_size": page_size,
        }


@app.get("/internal/feedback/{message_id}", dependencies=[Depends(require_service_token)])
def get_feedback(message_id: uuid.UUID):
    with Session(create_engine(get_settings().pg_dsn)) as session:
        feedback, message, question, conversation, citations = feedback_detail(session, message_id)
        return {
            "message_id": str(message.id),
            "request_id": message.request_id,
            "user_id": conversation.user_id,
            "value": feedback.value,
            "question": question.original_question or question.content,
            "answer": message.content,
            "outcome": message.outcome,
            "model": message.model,
            "authorized_kb_ids": question.authorized_kb_ids,
            "citations": citations,
            "link": golden_links(session).get(str(message.id)),
        }


@app.post("/internal/feedback/{message_id}/golden", dependencies=[Depends(require_service_token)])
def add_feedback_to_golden(message_id: uuid.UUID, payload: FeedbackGoldenRequest):
    with Session(create_engine(get_settings().pg_dsn)) as session:
        feedback, message, question, _, citations = feedback_detail(session, message_id)
        if feedback.value != "not_helpful":
            raise APIError(409, "CONFLICT", "只有无用反馈需要加入回归问题集")
        existing = golden_links(session).get(str(message.id))
        if existing:
            dataset = session.get(EvaluationDataset, uuid.UUID(existing["dataset_id"]))
            return {**existing, "content_sha256": dataset.content_sha256, "duplicate": True}
        dataset = session.get(EvaluationDataset, payload.dataset_id)
        if not dataset:
            raise APIError(404, "NOT_FOUND", "基础数据集不存在")
        if str(dataset.kb_id) not in question.authorized_kb_ids:
            raise APIError(403, "FORBIDDEN", "不能把反馈加入未授权知识库的数据集")
        document = session.get(Document, payload.document_id or dataset.document_id)
        if not document or document.kb_id != dataset.kb_id or document.id != dataset.document_id:
            raise APIError(400, "VALIDATION_FAILED", "必须沿用基础数据集的知识库和标准文档")
        source_text = payload.source_text.strip()
        if payload.answerable:
            if not source_text:
                raise APIError(400, "VALIDATION_FAILED", "可回答用例必须填写标准原文")
            version = session.scalar(
                select(DocumentVersion).where(
                    DocumentVersion.document_id == document.id,
                    DocumentVersion.version == document.current_version,
                    DocumentVersion.status == "ready",
                )
            )
            chunks = (
                session.scalars(
                    select(DocumentChunk).where(DocumentChunk.document_version_id == version.id)
                ).all()
                if version
                else []
            )
            if not any(source_text in chunk.content for chunk in chunks):
                raise APIError(400, "VALIDATION_FAILED", "标准原文必须来自当前文档分块")
        else:
            source_text = ""
        case_id = f"fb-{uuid.uuid4().hex[:16]}"
        case = {
            "id": case_id,
            "question": question.original_question or question.content,
            "answerable": payload.answerable,
            "source_text": source_text,
            "document": document.filename,
            "heading_path": payload.heading_path,
            "content_hash": hashlib.sha256(source_text.encode()).hexdigest(),
            "source_message_id": str(message.id),
        }
        if payload.answerable and citations:
            matched = next(
                (
                    item
                    for item in citations
                    if item.get("accessible") and source_text in item.get("content", "")
                ),
                None,
            )
            if matched:
                case["heading_path"] = matched["heading_path"]
        cases = [*dataset.cases, case]
        digest = hashlib.sha256(
            json.dumps(cases, ensure_ascii=False, sort_keys=True).encode()
        ).hexdigest()
        duplicate_version = session.scalar(
            select(EvaluationDataset).where(
                EvaluationDataset.kb_id == dataset.kb_id,
                EvaluationDataset.version == payload.version,
            )
        )
        if duplicate_version:
            raise APIError(409, "CONFLICT", "相同版本号不能导入不同内容")
        created = EvaluationDataset(
            id=uuid.uuid4(),
            kb_id=dataset.kb_id,
            document_id=document.id,
            version=payload.version,
            content_sha256=digest,
            cases=cases,
            created_by=payload.user_id,
        )
        session.add(created)
        session.commit()
        return {
            "dataset_id": str(created.id),
            "dataset_version": created.version,
            "case_id": case_id,
            "content_sha256": digest,
            "duplicate": False,
        }

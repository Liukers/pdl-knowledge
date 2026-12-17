import hashlib
import json
import uuid

from fastapi import Depends, Request
from pydantic import BaseModel, Field
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.embedding_runtime import active_embedding_space
from app.errors import APIError
from app.main import app
from app.models import Document, DocumentVersion, IngestJob, InternalRequestRecord
from app.security import require_service_token


class DocumentCreateRequest(BaseModel):
    id: uuid.UUID
    kb_id: uuid.UUID
    object_key: str = Field(min_length=1, max_length=512)
    filename: str = Field(min_length=1, max_length=512)
    mime_type: str = Field(min_length=1, max_length=255)
    content_hash: str = Field(min_length=64, max_length=64)
    size_bytes: int | None = Field(default=None, ge=0)
    idempotency_key: str = Field(min_length=8, max_length=128)


def parser_for(filename: str) -> str:
    lower = filename.lower()
    if lower.endswith(".txt"):
        return "text"
    if lower.endswith(".docx"):
        return "docx"
    if lower.endswith(".pdf"):
        return "pdf"
    return "markdown"


class DocumentVersionCreateRequest(BaseModel):
    object_key: str = Field(min_length=1, max_length=512)
    filename: str = Field(min_length=1, max_length=512)
    mime_type: str = Field(min_length=1, max_length=255)
    content_hash: str = Field(min_length=64, max_length=64)
    size_bytes: int = Field(ge=0)
    idempotency_key: str = Field(min_length=8, max_length=128)


def register_document(payload: DocumentCreateRequest, request_id: str = "") -> dict:
    settings = get_settings()
    request_hash = hashlib.sha256(
        json.dumps(payload.model_dump(mode="json"), sort_keys=True, ensure_ascii=False).encode(
            "utf-8"
        )
    ).hexdigest()
    engine = create_engine(settings.pg_dsn)
    try:
        with Session(engine) as session:
            existing = session.scalar(
                select(InternalRequestRecord).where(
                    InternalRequestRecord.idempotency_key == payload.idempotency_key
                )
            )
            if existing:
                if existing.request_hash != request_hash:
                    raise APIError(400, "VALIDATION_FAILED", "同一幂等键不能用于不同文件")
                return existing.response_json
            version_id = uuid.uuid4()
            job_id = uuid.uuid4()
            document = Document(
                id=payload.id,
                kb_id=payload.kb_id,
                object_key=payload.object_key,
                filename=payload.filename,
                mime_type=payload.mime_type,
                status="uploaded",
                enabled=True,
            )
            parser = parser_for(payload.filename)
            space = active_embedding_space(session)
            version = DocumentVersion(
                id=version_id,
                document_id=payload.id,
                embedding_space_id=space.id,
                version=1,
                object_key=payload.object_key,
                filename=payload.filename,
                mime_type=payload.mime_type,
                content_hash=payload.content_hash,
                size_bytes=payload.size_bytes,
                parser=parser,
                embedding_model=space.model,
                chunker_version="v1",
                status="uploaded",
            )
            job = IngestJob(
                id=job_id,
                document_version_id=version_id,
                status="queued",
                request_id=request_id,
            )
            response = {
                "document_id": str(payload.id),
                "document_version_id": str(version_id),
                "job_id": str(job_id),
                "status": "queued",
            }
            session.add_all([document, version, job])
            session.add(
                InternalRequestRecord(
                    id=uuid.uuid4(),
                    idempotency_key=payload.idempotency_key,
                    request_hash=request_hash,
                    response_json=response,
                )
            )
            session.commit()
            return response
    finally:
        engine.dispose()


@app.post("/internal/documents", dependencies=[Depends(require_service_token)])
def internal_create_document(payload: DocumentCreateRequest, request: Request) -> dict:
    response = register_document(payload, request.state.request_id)
    response["request_id"] = request.state.request_id
    return response


@app.post(
    "/internal/documents/{document_id}/versions",
    dependencies=[Depends(require_service_token)],
)
def create_document_version(
    document_id: uuid.UUID, payload: DocumentVersionCreateRequest, request: Request
) -> dict:
    settings = get_settings()
    request_hash = hashlib.sha256(
        json.dumps(
            {"document_id": str(document_id), **payload.model_dump(mode="json")},
            sort_keys=True,
            ensure_ascii=False,
        ).encode()
    ).hexdigest()
    with Session(create_engine(settings.pg_dsn)) as session:
        existing_request = session.scalar(
            select(InternalRequestRecord).where(
                InternalRequestRecord.idempotency_key == payload.idempotency_key
            )
        )
        if existing_request:
            if existing_request.request_hash != request_hash:
                raise APIError(400, "VALIDATION_FAILED", "同一幂等键不能用于不同文件")
            return existing_request.response_json
        document = session.get(Document, document_id)
        if not document:
            raise APIError(404, "NOT_FOUND", "文档不存在")
        active = session.scalar(
            select(IngestJob)
            .join(DocumentVersion, IngestJob.document_version_id == DocumentVersion.id)
            .where(
                DocumentVersion.document_id == document_id,
                IngestJob.status.in_(["queued", "running"]),
            )
        )
        if active:
            raise APIError(409, "CONFLICT", "文档已有处理中任务，请等待完成后再上传新版本")
        current = session.scalar(
            select(DocumentVersion).where(
                DocumentVersion.document_id == document_id,
                DocumentVersion.version == document.current_version,
            )
        )
        if current and current.content_hash == payload.content_hash:
            raise APIError(409, "CONFLICT", "文件内容与当前版本相同，无需上传新版本")
        latest = session.scalar(
            select(DocumentVersion)
            .where(DocumentVersion.document_id == document_id)
            .order_by(DocumentVersion.version.desc())
        )
        version_id = uuid.uuid4()
        job_id = uuid.uuid4()
        space = active_embedding_space(session)
        version = DocumentVersion(
            id=version_id,
            document_id=document_id,
            embedding_space_id=space.id,
            version=(latest.version if latest else 0) + 1,
            object_key=payload.object_key,
            filename=payload.filename,
            mime_type=payload.mime_type,
            content_hash=payload.content_hash,
            size_bytes=payload.size_bytes,
            parser=parser_for(payload.filename),
            embedding_model=space.model,
            chunker_version=latest.chunker_version if latest else "v1",
            status="uploaded",
        )
        job = IngestJob(
            id=job_id,
            document_version_id=version_id,
            status="queued",
            request_id=request.state.request_id,
        )
        response = {
            "document_id": str(document_id),
            "document_version_id": str(version_id),
            "job_id": str(job_id),
            "status": "queued",
            "version": version.version,
        }
        session.add_all([version, job])
        document.failure_reason = None
        session.add(
            InternalRequestRecord(
                id=uuid.uuid4(),
                idempotency_key=payload.idempotency_key,
                request_hash=request_hash,
                response_json=response,
            )
        )
        session.commit()
        return response

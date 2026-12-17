import base64
import uuid
from urllib.parse import urlsplit

from fastapi import Depends, Request, Response
from minio import Minio
from pydantic import BaseModel
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.embedding_runtime import active_embedding_space
from app.errors import APIError
from app.ingestion.replay import replay_key
from app.main import app
from app.models import (
    CleanupTask,
    Document,
    DocumentChunk,
    DocumentVersion,
    IngestJob,
    InternalRequestRecord,
)
from app.security import require_service_token


def session_for(settings):
    return Session(create_engine(settings.pg_dsn))


def minio_for(settings):
    parsed = urlsplit(settings.minio_endpoint)
    return Minio(
        parsed.netloc,
        access_key=settings.minio_access_key,
        secret_key=settings.minio_secret_key,
        secure=parsed.scheme == "https",
    )


def document_response(document: Document, latest: DocumentVersion | None = None):
    result = {
        "id": str(document.id),
        "kb_id": str(document.kb_id),
        "object_key": document.object_key,
        "filename": document.filename,
        "mime_type": document.mime_type,
        "status": document.status,
        "enabled": document.enabled,
        "current_version": document.current_version,
        "failure_reason": document.failure_reason,
    }
    if latest:
        result.update(
            {
                "latest_version": latest.version,
                "latest_status": latest.status,
                "latest_filename": latest.filename,
            }
        )
    return result


def document_parsing_response(
    document: Document,
    selected: DocumentVersion,
    versions: list[DocumentVersion],
    job: IngestJob | None,
    chunks,
    parsed_text: str | None,
) -> dict:
    failure_reason = None
    if selected.status == "failed":
        failure_reason = job.last_error if job else None
        if not failure_reason and selected.version == versions[0].version:
            failure_reason = document.failure_reason
    return {
        "document_id": str(document.id),
        "version": selected.version,
        "current_version": document.current_version,
        "filename": selected.filename or document.filename,
        "status": selected.status,
        "parser": selected.parser,
        "chunker_version": selected.chunker_version,
        "failure_reason": failure_reason,
        "parsed_text": parsed_text,
        "versions": [
            {
                "version": item.version,
                "status": item.status,
                "filename": item.filename or document.filename,
            }
            for item in versions
        ],
        "chunks": [
            {
                "chunk_index": chunk.chunk_index,
                "heading_path": chunk.heading_path,
                "token_count": chunk.token_count,
                "character_count": len(chunk.content),
                "content": chunk.content,
            }
            for chunk in chunks
        ],
    }


@app.get("/internal/documents/{document_id}", dependencies=[Depends(require_service_token)])
def get_document(document_id: uuid.UUID):
    settings = get_settings()
    with session_for(settings) as session:
        document = session.get(Document, document_id)
        if not document:
            raise APIError(404, "NOT_FOUND", "文档不存在")
        latest = session.scalar(
            select(DocumentVersion)
            .where(DocumentVersion.document_id == document_id)
            .order_by(DocumentVersion.version.desc())
            .limit(1)
        )
        return document_response(document, latest)


@app.get(
    "/internal/documents/{document_id}/parsing",
    dependencies=[Depends(require_service_token)],
)
def read_document_parsing(document_id: uuid.UUID, version: int | None = None):
    settings = get_settings()
    with session_for(settings) as session:
        document = session.get(Document, document_id)
        if not document:
            raise APIError(404, "NOT_FOUND", "文档不存在")
        versions = session.scalars(
            select(DocumentVersion)
            .where(DocumentVersion.document_id == document_id)
            .order_by(DocumentVersion.version.desc())
        ).all()
        if not versions:
            raise APIError(404, "NOT_FOUND", "文档版本不存在")
        if version is None:
            selected = next(
                (
                    item
                    for item in versions
                    if item.version == document.current_version and item.status == "ready"
                ),
                versions[0],
            )
        else:
            selected = next((item for item in versions if item.version == version), None)
            if not selected:
                raise APIError(404, "NOT_FOUND", "文档版本不存在")
        job = session.scalar(
            select(IngestJob)
            .where(IngestJob.document_version_id == selected.id)
            .order_by(IngestJob.created_at.desc())
            .limit(1)
        )
        chunks = []
        parsed_text = None
        if selected.status == "ready":
            chunks = session.execute(
                select(
                    DocumentChunk.chunk_index,
                    DocumentChunk.heading_path,
                    DocumentChunk.token_count,
                    DocumentChunk.content,
                )
                .where(DocumentChunk.document_version_id == selected.id)
                .order_by(DocumentChunk.chunk_index)
            ).all()
            response = minio_for(settings).get_object(
                settings.minio_bucket, replay_key(selected.id)
            )
            try:
                content = response.read(settings.ingestion_max_text_chars + 1)
            finally:
                response.close()
                response.release_conn()
            if len(content) > settings.ingestion_max_text_chars:
                raise APIError(500, "INTERNAL", "解析文本超过读取上限")
            try:
                parsed_text = content.decode("utf-8")
            except UnicodeDecodeError as error:
                raise APIError(500, "INTERNAL", "解析文本不是有效 UTF-8") from error
        return document_parsing_response(document, selected, versions, job, chunks, parsed_text)


@app.get(
    "/internal/documents/{document_id}/original",
    dependencies=[Depends(require_service_token)],
)
def read_document_original(document_id: uuid.UUID, version: int | None = None):
    settings = get_settings()
    with session_for(settings) as session:
        document = session.get(Document, document_id)
        if not document:
            raise APIError(404, "NOT_FOUND", "文档不存在")
        object_key = document.object_key
        filename = document.filename
        mime_type = document.mime_type
        resolved_version = document.current_version
        if version is not None:
            source = session.scalar(
                select(DocumentVersion).where(
                    DocumentVersion.document_id == document_id,
                    DocumentVersion.version == version,
                    DocumentVersion.status == "ready",
                )
            )
            if not source:
                raise APIError(404, "NOT_FOUND", "文档版本不存在或不可用")
            object_key = source.object_key
            filename = source.filename
            mime_type = source.mime_type
            resolved_version = source.version
        response = minio_for(settings).get_object(settings.minio_bucket, object_key)
        try:
            content = response.read(21 << 20)
        finally:
            response.close()
            response.release_conn()
        if len(content) > 20 << 20:
            raise APIError(413, "UPLOAD_REJECTED", "原件超过 20 MB 读取上限")
        return Response(
            content=content,
            media_type=mime_type,
            headers={
                "Content-Length": str(len(content)),
                "X-Document-Version": str(resolved_version or 0),
                "X-Document-Mime-Type": mime_type,
                "X-Document-Filename": base64.b64encode(filename.encode()).decode(),
            },
        )


@app.get(
    "/internal/knowledge-bases/{kb_id}/documents", dependencies=[Depends(require_service_token)]
)
def list_documents(kb_id: uuid.UUID):
    settings = get_settings()
    with session_for(settings) as session:
        documents = session.scalars(
            select(Document).where(Document.kb_id == kb_id).order_by(Document.created_at)
        ).all()
        items = []
        for document in documents:
            latest = session.scalar(
                select(DocumentVersion)
                .where(DocumentVersion.document_id == document.id)
                .order_by(DocumentVersion.version.desc())
                .limit(1)
            )
            items.append(document_response(document, latest))
        return {"items": items}


@app.post(
    "/internal/documents/{document_id}/reindex", dependencies=[Depends(require_service_token)]
)
def reindex_document(document_id: uuid.UUID, request: Request):
    settings = get_settings()
    with session_for(settings) as session:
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
            return {
                "job_id": str(active.id),
                "document_version_id": str(active.document_version_id),
                "status": active.status,
            }
        latest = session.scalar(
            select(DocumentVersion)
            .where(DocumentVersion.document_id == document_id)
            .order_by(DocumentVersion.version.desc())
        )
        version_number = (latest.version if latest else 0) + 1
        space = active_embedding_space(session)
        version = DocumentVersion(
            id=uuid.uuid4(),
            document_id=document_id,
            embedding_space_id=space.id,
            version=version_number,
            object_key=latest.object_key if latest else document.object_key,
            filename=latest.filename if latest else document.filename,
            mime_type=latest.mime_type if latest else document.mime_type,
            content_hash=latest.content_hash if latest else "0" * 64,
            size_bytes=latest.size_bytes if latest else None,
            parser=latest.parser if latest else "markdown",
            embedding_model=space.model,
            chunker_version=latest.chunker_version if latest else "v1",
            status="uploaded",
        )
        job = IngestJob(
            id=uuid.uuid4(),
            document_version_id=version.id,
            status="queued",
            request_id=request.state.request_id,
        )
        session.add_all([version, job])
        session.commit()
        return {"job_id": str(job.id), "document_version_id": str(version.id), "status": "queued"}


class EnabledRequest(BaseModel):
    enabled: bool


@app.patch(
    "/internal/documents/{document_id}/enabled", dependencies=[Depends(require_service_token)]
)
def set_document_enabled(document_id: uuid.UUID, payload: EnabledRequest):
    settings = get_settings()
    with session_for(settings) as session:
        document = session.get(Document, document_id)
        if not document:
            raise APIError(404, "NOT_FOUND", "文档不存在")
        document.enabled = payload.enabled
        session.commit()
        return {"id": str(document_id), "enabled": document.enabled}


@app.delete("/internal/documents/{document_id}", dependencies=[Depends(require_service_token)])
def delete_document(document_id: uuid.UUID, request: Request):
    settings = get_settings()
    with session_for(settings) as session:
        document = session.get(Document, document_id)
        if not document:
            return {"deleted": True, "task_id": None}
        versions = session.scalars(
            select(DocumentVersion).where(DocumentVersion.document_id == document_id)
        ).all()
        keys = [document.object_key] + [replay_key(version.id) for version in versions]
        task = CleanupTask(
            id=uuid.uuid4(),
            document_id=document_id,
            object_keys=keys,
            request_id=request.state.request_id,
        )
        document.status = "deleting"
        document.enabled = False
        session.add(task)
        session.commit()
        return {"deleted": False, "task_id": str(task.id), "status": "deleting"}


def run_cleanup_once(settings) -> bool:
    with session_for(settings) as session:
        task = session.scalar(
            select(CleanupTask)
            .where(CleanupTask.status == "queued")
            .order_by(CleanupTask.created_at)
            .with_for_update(skip_locked=True)
        )
        if not task:
            return False
        try:
            client = minio_for(settings)
            for key in task.object_keys:
                client.remove_object(settings.minio_bucket, key)
            document = session.get(Document, task.document_id)
            if document:
                session.query(InternalRequestRecord).filter(
                    InternalRequestRecord.response_json["document_id"].as_string()
                    == str(task.document_id)
                ).delete()
                session.delete(document)
            session.delete(task)
            session.commit()
        except Exception as error:
            session.rollback()
            task.attempts += 1
            task.last_error = str(error)[:2000]
            task.status = "failed" if task.attempts >= task.max_attempts else "queued"
            session.commit()
        return True


@app.delete("/internal/knowledge-bases/{kb_id}", dependencies=[Depends(require_service_token)])
def delete_knowledge_base(kb_id: uuid.UUID):
    settings = get_settings()
    with session_for(settings) as session:
        documents = session.scalars(select(Document).where(Document.kb_id == kb_id)).all()
        client = minio_for(settings)
        try:
            for document in documents:
                versions = session.scalars(
                    select(DocumentVersion).where(DocumentVersion.document_id == document.id)
                ).all()
                client.remove_object(settings.minio_bucket, document.object_key)
                for version in versions:
                    client.remove_object(settings.minio_bucket, replay_key(version.id))
            for document in documents:
                session.query(InternalRequestRecord).filter(
                    InternalRequestRecord.response_json["document_id"].as_string()
                    == str(document.id)
                ).delete()
                session.delete(document)
            session.commit()
        except Exception as error:
            session.rollback()
            raise APIError(503, "INTERNAL", "知识库文档清理失败") from error
        return {"deleted": True, "documents": len(documents)}

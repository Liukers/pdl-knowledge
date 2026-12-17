import uuid

from fastapi import Depends, Request
from pydantic import BaseModel, Field
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.config import get_settings
from app.documents import app, require_service_token
from app.embedding_runtime import active_embedding_space, embedding_provider_for_space
from app.errors import APIError
from app.models import DebugOperation, Document
from app.providers.base import ProviderError
from app.retrieval import embed_batches, retrieve_with_trace


class RetrievalTestRequest(BaseModel):
    kb_id: uuid.UUID
    question: str = Field(min_length=1, max_length=2000)


@app.post("/internal/retrieval-test", dependencies=[Depends(require_service_token)])
def retrieval_test(payload: RetrievalTestRequest, request: Request):
    question = payload.question.strip()
    if not question:
        raise APIError(400, "VALIDATION_FAILED", "测试问题不能为空")
    settings = get_settings()
    usage = {"tokens": 0, "complete": True}
    provider = None
    with Session(create_engine(settings.pg_dsn)) as session:
        space = active_embedding_space(session)
        operation = DebugOperation(
            id=uuid.uuid4(),
            operation="retrieval_test",
            kb_id=payload.kb_id,
            provider=space.provider,
            model=space.model,
            debug=True,
            request_id=request.state.request_id,
        )
        try:
            provider = embedding_provider_for_space(settings, space)
            query_vector = embed_batches(
                provider, [question], max_chars=settings.embedding_batch_max_chars, usage=usage
            )[0]
            trace = retrieve_with_trace(session, [payload.kb_id], query_vector, space=space)
        except ProviderError as error:
            operation.embedding_usage_complete = False
            session.add(operation)
            session.commit()
            raise APIError(error.http_status, error.code, error.message) from error
        finally:
            if provider:
                provider.close()
        operation.embedding_tokens = usage["tokens"] if usage["complete"] else None
        operation.embedding_usage_complete = usage["complete"]
        session.add(operation)
        document_ids = {candidate.document_id for candidate in trace.candidates}
        documents = {
            document.id: document
            for document in session.query(Document).filter(Document.id.in_(document_ids)).all()
        }
        session.commit()
        selected_ids = {
            candidate.chunk.id: index + 1 for index, candidate in enumerate(trace.selected)
        }
        return {
            "debug": True,
            "question": question,
            "threshold": trace.threshold,
            "candidate_limit": 20,
            "top_k": 8,
            "candidate_count": len(trace.candidates),
            "selected_count": len(trace.selected),
            "embedding_space": {
                "id": str(space.id),
                "provider": space.provider,
                "model": space.model,
                "generation": space.generation,
            },
            "candidates": [
                {
                    "rank": index,
                    "chunk_id": str(candidate.chunk.id),
                    "document_id": str(candidate.document_id),
                    "document_name": documents[candidate.document_id].filename,
                    "document_version_id": str(candidate.chunk.document_version_id),
                    "heading_path": candidate.chunk.heading_path,
                    "content": candidate.chunk.content,
                    "token_count": candidate.chunk.token_count,
                    "similarity": candidate.similarity,
                    "below_threshold": candidate.similarity < trace.threshold,
                    "duplicate": candidate.chunk.id in trace.duplicate_chunk_ids,
                    "selected": candidate.chunk.id in selected_ids,
                    "context_rank": selected_ids.get(candidate.chunk.id),
                }
                for index, candidate in enumerate(trace.candidates, start=1)
            ],
            "request_id": request.state.request_id,
        }

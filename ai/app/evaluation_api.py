import hashlib
import json
import uuid

from fastapi import Depends, Request, Response
from pydantic import BaseModel, Field
from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.errors import APIError
from app.evaluation import EvaluationService
from app.evaluation_markdown import build_evaluation_markdown
from app.main import app
from app.models import Document, EvaluationDataset, EvaluationResult, EvaluationRun
from app.prompt_versions import EVALUATION_PROMPT_VERSION
from app.security import require_service_token


class DatasetImport(BaseModel):
    user_id: int
    kb_id: uuid.UUID
    document_id: uuid.UUID
    version: str = Field(min_length=1, max_length=128)
    cases: list[dict] = Field(min_length=1, max_length=1000)


class RunCreate(BaseModel):
    user_id: int
    dataset_id: uuid.UUID
    space_id: uuid.UUID | None = None


def validate_cases(cases: list[dict]) -> None:
    ids = set()
    for case in cases:
        case_id = str(case.get("id", ""))
        if not case_id or len(case_id) > 64 or case_id in ids:
            raise APIError(400, "VALIDATION_FAILED", "用例 ID 为空、过长或重复")
        ids.add(case_id)
        if not str(case.get("question", "")).strip() or not isinstance(
            case.get("answerable"), bool
        ):
            raise APIError(400, "VALIDATION_FAILED", "用例问题或 answerable 无效")
        if case["answerable"]:
            source = str(case.get("source_text", ""))
            digest = hashlib.sha256(source.encode()).hexdigest()
            if not source or digest != case.get("content_hash"):
                raise APIError(400, "VALIDATION_FAILED", "可回答用例标准原文或哈希无效")


def dataset_response(dataset: EvaluationDataset) -> dict:
    return {
        "id": str(dataset.id),
        "kb_id": str(dataset.kb_id),
        "document_id": str(dataset.document_id),
        "version": dataset.version,
        "content_sha256": dataset.content_sha256,
        "case_count": len(dataset.cases),
        "created_at": dataset.created_at.isoformat(),
    }


@app.post(
    "/internal/evaluation-datasets",
    dependencies=[Depends(require_service_token)],
)
def import_dataset(payload: DatasetImport):
    validate_cases(payload.cases)
    settings = get_settings()
    digest = hashlib.sha256(
        json.dumps(payload.cases, ensure_ascii=False, sort_keys=True).encode()
    ).hexdigest()
    with Session(create_engine(settings.pg_dsn)) as session:
        document = session.get(Document, payload.document_id)
        if not document or document.kb_id != payload.kb_id:
            raise APIError(400, "VALIDATION_FAILED", "金标准文档与知识库不匹配")
        dataset = session.scalar(
            select(EvaluationDataset).where(
                EvaluationDataset.kb_id == payload.kb_id,
                EvaluationDataset.version == payload.version,
            )
        )
        if dataset:
            if dataset.content_sha256 != digest:
                raise APIError(409, "CONFLICT", "相同版本号不能导入不同内容")
            return dataset_response(dataset)
        dataset = EvaluationDataset(
            id=uuid.uuid4(),
            kb_id=payload.kb_id,
            document_id=payload.document_id,
            version=payload.version,
            content_sha256=digest,
            cases=payload.cases,
            created_by=payload.user_id,
        )
        session.add(dataset)
        session.commit()
        return dataset_response(dataset)


@app.get(
    "/internal/evaluation-datasets",
    dependencies=[Depends(require_service_token)],
)
def list_datasets(kb_id: uuid.UUID | None = None):
    with Session(create_engine(get_settings().pg_dsn)) as session:
        query = select(EvaluationDataset)
        if kb_id:
            query = query.where(EvaluationDataset.kb_id == kb_id)
        datasets = session.scalars(
            query.order_by(EvaluationDataset.created_at.desc()).limit(100)
        ).all()
        return {"items": [dataset_response(dataset) for dataset in datasets]}


@app.post("/internal/evaluations", dependencies=[Depends(require_service_token)])
def create_evaluation(payload: RunCreate, request: Request):
    settings = get_settings()
    with Session(create_engine(settings.pg_dsn)) as session:
        dataset = session.get(EvaluationDataset, payload.dataset_id)
        if not dataset:
            raise APIError(404, "NOT_FOUND", "评测数据集不存在")
        cases = dataset.cases
        document_id = dataset.document_id
        document = session.get(Document, document_id)
        document_version = document.current_version if document else None
    service = EvaluationService(settings, "api-create")
    try:
        run_id = service.create_run(
            cases,
            {
                "provider_mode": "real",
                "chat_model": settings.chat_model,
                "chat_vendor": settings.chat_vendor,
                "chat_thinking_mode": settings.chat_thinking_mode,
                "chunker_version": "v1",
                "prompt_version": EVALUATION_PROMPT_VERSION,
                "document_version": document_version,
                "candidate_count": 20,
                "top_k": 8,
            },
            payload.space_id,
            dataset.id,
            document_id,
            payload.user_id,
            request.state.request_id,
        )
    finally:
        service.close()
    return {"id": str(run_id), "status": "queued", "request_id": request.state.request_id}


def run_response(session: Session, run: EvaluationRun, detail: bool = False) -> dict:
    counts = session.execute(
        select(EvaluationResult.status, func.count())
        .where(EvaluationResult.run_id == run.id)
        .group_by(EvaluationResult.status)
    ).all()
    progress = {status: count for status, count in counts}
    result = {
        "id": str(run.id),
        "dataset_id": str(run.dataset_id) if run.dataset_id else None,
        "status": run.status,
        "config_snapshot": run.config_snapshot,
        "metrics": run.metrics,
        "progress": progress,
        "request_id": run.request_id,
        "created_at": run.created_at.isoformat(),
        "completed_at": run.completed_at.isoformat() if run.completed_at else None,
    }
    if detail:
        dataset = session.get(EvaluationDataset, run.dataset_id) if run.dataset_id else None
        questions = {case["id"]: case["question"] for case in dataset.cases} if dataset else {}
        results = session.scalars(
            select(EvaluationResult)
            .where(EvaluationResult.run_id == run.id)
            .order_by(EvaluationResult.case_id)
        ).all()
        result["results"] = [
            {
                "case_id": item.case_id,
                "question": questions.get(item.case_id, ""),
                "status": item.status,
                "hit": item.hit,
                "outcome": item.outcome,
                "citation_correct": item.citation_correct,
                "top_chunk_ids": item.top_chunk_ids,
                "latency_ms": item.latency_ms,
                "first_token_latency_ms": item.first_token_latency_ms,
                "prompt_tokens": item.prompt_tokens,
                "completion_tokens": item.completion_tokens,
                "embedding_tokens": item.embedding_tokens,
                "error": item.error,
            }
            for item in results
        ]
    return result


@app.get("/internal/evaluations", dependencies=[Depends(require_service_token)])
def list_evaluations():
    with Session(create_engine(get_settings().pg_dsn)) as session:
        runs = session.scalars(
            select(EvaluationRun)
            .where(EvaluationRun.dataset_id.is_not(None))
            .order_by(EvaluationRun.created_at.desc())
            .limit(100)
        ).all()
        return {"items": [run_response(session, run) for run in runs]}


@app.get("/internal/evaluations/{run_id}", dependencies=[Depends(require_service_token)])
def get_evaluation(run_id: uuid.UUID):
    with Session(create_engine(get_settings().pg_dsn)) as session:
        run = session.get(EvaluationRun, run_id)
        if not run:
            raise APIError(404, "NOT_FOUND", "评测运行不存在")
        return run_response(session, run, True)


@app.get(
    "/internal/evaluations/{run_id}/export/markdown",
    dependencies=[Depends(require_service_token)],
)
def export_evaluation_markdown(run_id: uuid.UUID):
    with Session(create_engine(get_settings().pg_dsn)) as session:
        run = session.get(EvaluationRun, run_id)
        if not run:
            raise APIError(404, "NOT_FOUND", "评测运行不存在")
        dataset = session.get(EvaluationDataset, run.dataset_id) if run.dataset_id else None
        document = session.get(Document, run.document_id) if run.document_id else None
        results = session.scalars(
            select(EvaluationResult)
            .where(EvaluationResult.run_id == run.id)
            .order_by(EvaluationResult.case_id)
        ).all()
        report = build_evaluation_markdown(run, dataset, document, results)
        return Response(
            content=report,
            media_type="text/markdown; charset=utf-8",
            headers={
                "Cache-Control": "private, no-store",
                "X-Content-Type-Options": "nosniff",
                "Content-Security-Policy": "default-src 'none'",
            },
        )

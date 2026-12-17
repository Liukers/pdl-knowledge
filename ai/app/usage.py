import shutil
from datetime import UTC, datetime
from zoneinfo import ZoneInfo

from fastapi import Depends
from sqlalchemy import create_engine, func, or_, select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.main import app
from app.models import (
    DebugOperation,
    Document,
    DocumentVersion,
    EmbeddingSpace,
    EvaluationResult,
    EvaluationRun,
    Message,
)
from app.security import require_service_token


def usage_entry(entries: dict, provider: str | None, model: str | None) -> dict:
    provider = provider or "未记录"
    model = model or "未知模型"
    key = (provider, model)
    if key not in entries:
        entries[key] = {
            "provider": provider,
            "model": model,
            "chat_input_tokens": 0,
            "chat_output_tokens": 0,
            "embedding_tokens": 0,
            "missing_chat_fields": 0,
            "missing_embedding_fields": 0,
            "requests": 0,
        }
    return entries[key]


def add_tokens(entry: dict, field: str, value: int | None, missing: int) -> None:
    if value is not None:
        entry[field] += int(value)
    entry["missing_chat_fields" if field != "embedding_tokens" else "missing_embedding_fields"] += (
        missing
    )


@app.get("/internal/observability/usage", dependencies=[Depends(require_service_token)])
def usage_report():
    with Session(create_engine(get_settings().pg_dsn)) as session:
        now = datetime.now(ZoneInfo("Asia/Shanghai"))
        local_month = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
        month_start = local_month.astimezone(UTC)
        entries = {}

        direct_rows = session.execute(
            select(
                Message.provider,
                Message.model,
                func.count(Message.id),
                func.sum(Message.prompt_tokens),
                func.sum(Message.completion_tokens),
                func.count(Message.id).filter(Message.prompt_tokens.is_(None)),
                func.count(Message.id).filter(Message.completion_tokens.is_(None)),
            )
            .where(Message.role == "assistant", Message.created_at >= month_start)
            .group_by(Message.provider, Message.model)
        ).all()
        for (
            provider,
            model,
            requests,
            prompt,
            completion,
            missing_prompt,
            missing_completion,
        ) in direct_rows:
            entry = usage_entry(entries, provider, model)
            entry["requests"] += requests
            add_tokens(entry, "chat_input_tokens", prompt, missing_prompt)
            add_tokens(entry, "chat_output_tokens", completion, missing_completion)

        evaluation_chat_rows = session.execute(
            select(
                EvaluationRun.config_snapshot["chat_vendor"].as_string(),
                EvaluationRun.config_snapshot["chat_model"].as_string(),
                func.count(EvaluationResult.id),
                func.sum(EvaluationResult.prompt_tokens),
                func.sum(EvaluationResult.completion_tokens),
                func.count(EvaluationResult.id).filter(EvaluationResult.prompt_tokens.is_(None)),
                func.count(EvaluationResult.id).filter(
                    EvaluationResult.completion_tokens.is_(None)
                ),
            )
            .join(EvaluationRun, EvaluationResult.run_id == EvaluationRun.id)
            .where(EvaluationResult.created_at >= month_start)
            .group_by(
                EvaluationRun.config_snapshot,
                EvaluationRun.config_snapshot["chat_vendor"].as_string(),
                EvaluationRun.config_snapshot["chat_model"].as_string(),
            )
        ).all()
        for (
            provider,
            model,
            requests,
            prompt,
            completion,
            missing_prompt,
            missing_completion,
        ) in evaluation_chat_rows:
            entry = usage_entry(entries, provider, model)
            entry["requests"] += requests
            add_tokens(entry, "chat_input_tokens", prompt, missing_prompt)
            add_tokens(entry, "chat_output_tokens", completion, missing_completion)

        evaluation_embedding_rows = session.execute(
            select(
                EvaluationRun.config_snapshot["embedding_space"]["provider"].as_string(),
                EvaluationRun.config_snapshot["embedding_space"]["model"].as_string(),
                func.count(EvaluationResult.id),
                func.sum(EvaluationResult.embedding_tokens),
                func.count(EvaluationResult.id).filter(EvaluationResult.embedding_tokens.is_(None)),
            )
            .join(EvaluationRun, EvaluationResult.run_id == EvaluationRun.id)
            .where(EvaluationResult.created_at >= month_start)
            .group_by(
                EvaluationRun.config_snapshot,
                EvaluationRun.config_snapshot["embedding_space"]["provider"].as_string(),
                EvaluationRun.config_snapshot["embedding_space"]["model"].as_string(),
            )
        ).all()
        for provider, model, requests, tokens, missing in evaluation_embedding_rows:
            entry = usage_entry(entries, provider, model)
            entry["requests"] += requests
            add_tokens(entry, "embedding_tokens", tokens, missing)

        ingestion_rows = session.execute(
            select(
                EmbeddingSpace.provider,
                EmbeddingSpace.model,
                func.count(DocumentVersion.id),
                func.sum(DocumentVersion.embedding_tokens),
                func.count(DocumentVersion.id).filter(
                    or_(
                        DocumentVersion.embedding_tokens.is_(None),
                        DocumentVersion.embedding_usage_complete.is_(False),
                    )
                ),
            )
            .join(EmbeddingSpace, DocumentVersion.embedding_space_id == EmbeddingSpace.id)
            .where(DocumentVersion.created_at >= month_start)
            .group_by(EmbeddingSpace.provider, EmbeddingSpace.model)
        ).all()
        for provider, model, requests, tokens, missing in ingestion_rows:
            entry = usage_entry(entries, provider, model)
            entry["requests"] += requests
            add_tokens(entry, "embedding_tokens", tokens, missing)

        debug_operations, debug_tokens, debug_missing = session.execute(
            select(
                func.count(DebugOperation.id),
                func.sum(DebugOperation.embedding_tokens),
                func.count(DebugOperation.id).filter(
                    or_(
                        DebugOperation.embedding_tokens.is_(None),
                        DebugOperation.embedding_usage_complete.is_(False),
                    )
                ),
            ).where(DebugOperation.debug.is_(True), DebugOperation.created_at >= month_start)
        ).one()
        statuses = dict(
            session.execute(
                select(Document.status, func.count(Document.id)).group_by(Document.status)
            ).all()
        )
        version_count, original_bytes, missing_sizes = session.execute(
            select(
                func.count(DocumentVersion.id),
                func.sum(DocumentVersion.size_bytes),
                func.count(DocumentVersion.id).filter(DocumentVersion.size_bytes.is_(None)),
            )
        ).one()
        postgres_bytes = session.scalar(select(func.pg_database_size(func.current_database())))
        disk = shutil.disk_usage(get_settings().health_disk_path)
        items = sorted(entries.values(), key=lambda item: (item["provider"], item["model"]))
        for item in items:
            item["complete"] = (
                not item["missing_chat_fields"] and not item["missing_embedding_fields"]
            )
        return {
            "month": local_month.strftime("%Y-%m"),
            "month_start": month_start.isoformat(),
            "generated_at": now.isoformat(),
            "documents": {"total": sum(statuses.values()), "by_status": statuses},
            "storage": {
                "document_versions": version_count,
                "original_bytes": original_bytes or 0,
                "missing_document_sizes": missing_sizes,
                "postgres_bytes": postgres_bytes or 0,
                "disk": {
                    "path": get_settings().health_disk_path,
                    "total_bytes": disk.total,
                    "used_bytes": disk.used,
                    "free_bytes": disk.free,
                },
            },
            "providers": items,
            "debug": {
                "operations": debug_operations,
                "embedding_tokens": debug_tokens or 0,
                "missing_embedding_fields": debug_missing,
                "complete": not debug_missing,
            },
        }

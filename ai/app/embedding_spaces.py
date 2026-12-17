import argparse
import json
import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

from app.config import Settings, get_settings
from app.ingestion.service import IngestionService
from app.models import Document, DocumentVersion, EmbeddingSpace, IngestJob
from app.worker import Worker


class EmbeddingSpaceService:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self.engine = create_engine(settings.pg_dsn)

    def close(self) -> None:
        self.engine.dispose()

    def list_spaces(self) -> list[dict]:
        with Session(self.engine) as session:
            spaces = session.scalars(
                select(EmbeddingSpace).order_by(EmbeddingSpace.generation)
            ).all()
            return [
                {
                    "id": str(space.id),
                    "generation": space.generation,
                    "provider": space.provider,
                    "model": space.model,
                    "dimensions": space.dimensions,
                    "similarity_threshold": space.similarity_threshold,
                    "status": space.status,
                    "last_error": space.last_error,
                }
                for space in spaces
            ]

    def ensure_candidate(
        self,
        generation: int,
        model: str,
        provider: str = "aliyun",
        dimensions: int = 1024,
        threshold: float | None = None,
    ) -> uuid.UUID:
        if generation not in (1, 2):
            raise ValueError("首版支持 generation 1 和 2；新增代次必须同时增加独立 HNSW migration")
        if not model.strip() or dimensions != 1024:
            raise ValueError("候选 Embedding 模型不能为空，当前向量列维度为 1024")
        name = f"{provider}-{model}-{dimensions}"
        with Session(self.engine) as session:
            space = session.scalar(
                select(EmbeddingSpace).where(EmbeddingSpace.generation == generation)
            )
            if space:
                if (space.model, space.provider, space.dimensions) != (
                    model,
                    provider,
                    dimensions,
                ):
                    raise ValueError("该 generation 已绑定不同模型，不能原地改变向量空间")
            else:
                space = EmbeddingSpace(
                    id=uuid.uuid4(),
                    name=name,
                    generation=generation,
                    provider=provider,
                    model=model,
                    dimensions=dimensions,
                    similarity_threshold=threshold
                    if threshold is not None
                    else self.settings.similarity_threshold,
                    status="building",
                )
                session.add(space)
            if threshold is not None:
                space.similarity_threshold = threshold
            session.commit()
            return space.id

    def create_rebuild(self, space_id: uuid.UUID) -> list[uuid.UUID]:
        job_ids = []
        with Session(self.engine) as session:
            space = session.get(EmbeddingSpace, space_id)
            if not space:
                raise ValueError("向量空间不存在")
            if space.status == "active":
                raise ValueError("active 空间不能原地重建，请创建候选代次")
            space.status = "building"
            space.last_error = None
            documents = session.scalars(
                select(Document).where(Document.status != "deleting").order_by(Document.created_at)
            ).all()
            for document in documents:
                ready = session.scalar(
                    select(DocumentVersion).where(
                        DocumentVersion.document_id == document.id,
                        DocumentVersion.embedding_space_id == space.id,
                        DocumentVersion.status == "ready",
                    )
                )
                if ready:
                    continue
                latest = session.scalar(
                    select(DocumentVersion)
                    .where(DocumentVersion.document_id == document.id)
                    .order_by(DocumentVersion.version.desc())
                )
                version = DocumentVersion(
                    id=uuid.uuid4(),
                    document_id=document.id,
                    embedding_space_id=space.id,
                    version=(latest.version if latest else 0) + 1,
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
                job = IngestJob(id=uuid.uuid4(), document_version_id=version.id)
                session.add_all([version, job])
                job_ids.append(job.id)
            session.commit()
        return job_ids

    def rebuild(self, space_id: uuid.UUID) -> dict:
        job_ids = self.create_rebuild(space_id)
        worker = Worker(self.settings, owner=f"embedding-rebuild-{space_id}")
        ingestion = IngestionService(self.settings)
        completed = 0
        try:
            for index, job_id in enumerate(job_ids):
                with Session(self.engine, expire_on_commit=False) as session:
                    job = session.get(IngestJob, job_id)
                    job.status = "running"
                    job.attempts += 1
                    job.lease_owner = worker.owner
                    job.lease_expires_at = datetime.now(UTC) + timedelta(seconds=30)
                    session.commit()
                    session.expunge(job)
                try:
                    ingestion.process(job)
                    worker.finish(job.id)
                    completed += 1
                except Exception as error:
                    worker.fail(job, error)
                    with Session(self.engine) as session:
                        for remaining_id in job_ids[index + 1 :]:
                            remaining = session.get(IngestJob, remaining_id)
                            remaining.status = "failed"
                            remaining.last_error = "重建已因前序失败中止"
                            version = session.get(DocumentVersion, remaining.document_version_id)
                            version.status = "failed"
                        space = session.get(EmbeddingSpace, space_id)
                        space.status = "failed"
                        space.last_error = str(error)[:2000]
                        session.commit()
                    return {
                        "space_id": str(space_id),
                        "status": "failed",
                        "completed": completed,
                        "total": len(job_ids),
                        "error": str(error)[:500],
                    }
            with Session(self.engine) as session:
                space = session.get(EmbeddingSpace, space_id)
                space.status = "ready"
                space.last_error = None
                session.commit()
            return {
                "space_id": str(space_id),
                "status": "ready",
                "completed": completed,
                "total": len(job_ids),
            }
        finally:
            ingestion.close()
            worker.close()

    def activate(self, space_id: uuid.UUID) -> dict:
        with Session(self.engine) as session:
            target = session.get(EmbeddingSpace, space_id, with_for_update=True)
            if not target or target.status not in ("ready", "active"):
                raise ValueError("只有完整重建成功的 ready 空间才能激活或回滚")
            documents = session.scalars(
                select(Document)
                .where(Document.status != "deleting")
                .with_for_update()
                .order_by(Document.id)
            ).all()
            target_versions = {}
            for document in documents:
                version = session.scalar(
                    select(DocumentVersion)
                    .where(
                        DocumentVersion.document_id == document.id,
                        DocumentVersion.embedding_space_id == target.id,
                        DocumentVersion.status == "ready",
                    )
                    .order_by(DocumentVersion.version.desc())
                    .limit(1)
                )
                if not version:
                    raise ValueError("目标空间缺少完整文档版本，禁止激活")
                target_versions[document.id] = version.version
            spaces = session.scalars(select(EmbeddingSpace).with_for_update()).all()
            for space in spaces:
                if space.status == "active":
                    space.status = "ready"
            for document in documents:
                document.current_version = target_versions[document.id]
                document.status = "ready"
                document.failure_reason = None
            target.status = "active"
            target.activated_at = datetime.now(UTC)
            target.last_error = None
            session.commit()
            return {
                "space_id": str(target.id),
                "generation": target.generation,
                "model": target.model,
                "documents": len(documents),
                "status": "active",
            }


def main() -> None:
    parser = argparse.ArgumentParser()
    subparsers = parser.add_subparsers(dest="command", required=True)
    subparsers.add_parser("list")
    rebuild = subparsers.add_parser("rebuild")
    rebuild.add_argument("--generation", type=int, required=True)
    rebuild.add_argument("--model", required=True)
    rebuild.add_argument("--provider", default="aliyun")
    rebuild.add_argument("--dimensions", type=int, default=1024)
    rebuild.add_argument("--threshold", type=float)
    activate = subparsers.add_parser("activate")
    activate.add_argument("--generation", type=int, required=True)
    args = parser.parse_args()
    settings = get_settings()
    service = EmbeddingSpaceService(settings)
    try:
        if args.command == "list":
            result = service.list_spaces()
        elif args.command == "rebuild":
            space_id = service.ensure_candidate(
                args.generation,
                args.model,
                args.provider,
                args.dimensions,
                args.threshold,
            )
            result = service.rebuild(space_id)
        else:
            with Session(service.engine) as session:
                space = session.scalar(
                    select(EmbeddingSpace).where(EmbeddingSpace.generation == args.generation)
                )
                if not space:
                    raise ValueError("目标 generation 不存在")
                space_id = space.id
            result = service.activate(space_id)
        print(json.dumps(result, ensure_ascii=False))
    finally:
        service.close()


if __name__ == "__main__":
    main()

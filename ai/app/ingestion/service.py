import uuid
from urllib.parse import urlsplit

from minio import Minio
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

from app.config import Settings
from app.embedding_runtime import embedding_provider_for_space
from app.ingestion.binary_parser import parse_bytes
from app.ingestion.chunker import chunk_document
from app.ingestion.persist import persist_parsed_chunks
from app.ingestion.replay import replay_key, store_replay
from app.models import Citation, Document, DocumentChunk, DocumentVersion, EmbeddingSpace, IngestJob
from app.providers.openai_embedding import OpenAICompatibleEmbeddingProvider
from app.retrieval import embed_batches

STAGES = ("uploaded", "queued", "parsing", "chunking", "embedding", "indexing", "ready")


def transition_version(version: DocumentVersion, target: str) -> None:
    if target not in STAGES or STAGES.index(target) != STAGES.index(version.status) + 1:
        raise ValueError(f"非法状态转换: {version.status} -> {target}")
    version.status = target


class IngestionService:
    def __init__(
        self,
        settings: Settings,
        provider: OpenAICompatibleEmbeddingProvider | None = None,
        observer=None,
    ) -> None:
        self.settings = settings
        self.engine = create_engine(settings.pg_dsn)
        self.provider = provider
        self.providers = {}
        self.observer = observer
        parsed = urlsplit(settings.minio_endpoint)
        self.minio = Minio(
            parsed.netloc,
            access_key=settings.minio_access_key,
            secret_key=settings.minio_secret_key,
            secure=parsed.scheme == "https",
        )

    def close(self) -> None:
        if self.provider:
            self.provider.close()
        for provider in self.providers.values():
            provider.close()
        self.engine.dispose()

    def _provider(self, space: EmbeddingSpace):
        if self.provider:
            return self.provider
        if space.id not in self.providers:
            self.providers[space.id] = embedding_provider_for_space(self.settings, space)
        return self.providers[space.id]

    def _stage(self, version_id: uuid.UUID, target: str) -> None:
        with Session(self.engine) as session:
            version = session.get(DocumentVersion, version_id)
            transition_version(version, target)
            document = session.get(Document, version.document_id)
            if document.current_version is None or document.current_version == version.version:
                document.status = target
            session.commit()
        if self.observer:
            self.observer(target)

    def _finalize(self, version_id: uuid.UUID) -> None:
        with Session(self.engine) as session:
            version = session.get(DocumentVersion, version_id)
            document = session.get(Document, version.document_id)
            active = session.scalar(select(EmbeddingSpace).where(EmbeddingSpace.status == "active"))
            is_active = bool(active and active.id == version.embedding_space_id)
            if is_active:
                document.current_version = version.version
                document.object_key = version.object_key or document.object_key
                document.filename = version.filename or document.filename
                document.mime_type = version.mime_type or document.mime_type
            document.status = "ready"
            document.failure_reason = None
            old_versions = []
            if is_active:
                old_versions = session.scalars(
                    select(DocumentVersion).where(
                        DocumentVersion.document_id == document.id,
                        DocumentVersion.version < version.version,
                        DocumentVersion.embedding_space_id == version.embedding_space_id,
                    )
                ).all()
            old_replay_keys = []
            for old in old_versions:
                cited = session.scalar(
                    select(Citation.id)
                    .join(DocumentChunk, Citation.chunk_id == DocumentChunk.id)
                    .where(DocumentChunk.document_version_id == old.id)
                    .limit(1)
                )
                if cited:
                    continue
                old_replay_keys.append(replay_key(old.id))
                session.delete(old)
            session.commit()
        for key in old_replay_keys:
            self.minio.remove_object(self.settings.minio_bucket, key)

    def process(self, job: IngestJob) -> None:
        with Session(self.engine, expire_on_commit=False) as session:
            version = session.get(DocumentVersion, job.document_version_id)
            space = session.get(EmbeddingSpace, version.embedding_space_id)
            document = session.get(Document, version.document_id)
            object_key = version.object_key or document.object_key
            filename = version.filename or document.filename
            kb_id = document.kb_id
            if version.status == "uploaded":
                self._stage(version.id, "queued")
            elif version.status != "ready":
                version.status = "uploaded"
                session.commit()
                self._stage(version.id, "queued")
        if version.status == "ready":
            self._finalize(version.id)
            return
        self._stage(job.document_version_id, "parsing")
        response = self.minio.get_object(self.settings.minio_bucket, object_key)
        try:
            content = response.read()
        finally:
            response.close()
            response.release_conn()
        parsed = parse_bytes(filename, content)
        if len(parsed.replay_text) > self.settings.ingestion_max_text_chars:
            raise ValueError(
                f"解析文本超过 {self.settings.ingestion_max_text_chars} 字符预算，请拆分文档"
            )
        store_replay(
            self.minio, self.settings.minio_bucket, job.document_version_id, parsed.replay_text
        )
        self._stage(job.document_version_id, "chunking")
        chunks = chunk_document(parsed)
        if len(chunks) > self.settings.ingestion_max_chunks:
            raise ValueError(f"分块数超过 {self.settings.ingestion_max_chunks} 预算，请拆分文档")
        self._stage(job.document_version_id, "embedding")
        embedding_usage = {"tokens": 0, "complete": True}
        vectors = embed_batches(
            self._provider(space),
            [chunk.content for chunk in chunks],
            max_chars=self.settings.embedding_batch_max_chars,
            pace_seconds=self.settings.embedding_batch_pace_seconds,
            usage=embedding_usage,
        )
        with Session(self.engine) as session:
            tracked_version = session.get(DocumentVersion, job.document_version_id)
            tracked_version.embedding_tokens = (
                embedding_usage["tokens"] if embedding_usage["complete"] else None
            )
            tracked_version.embedding_usage_complete = embedding_usage["complete"]
            session.commit()
        self._stage(job.document_version_id, "indexing")
        with Session(self.engine) as session:
            persist_parsed_chunks(session, job.document_version_id, kb_id, chunks, vectors, space)
            session.commit()
        self._stage(job.document_version_id, "ready")
        self._finalize(job.document_version_id)

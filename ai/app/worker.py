import logging
import os
import threading
import uuid
from collections.abc import Callable, Sequence
from datetime import UTC, datetime, timedelta

from sqlalchemy import create_engine, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.config import Settings
from app.models import Document, DocumentChunk, DocumentVersion, IngestJob, WorkerHeartbeat

logger = logging.getLogger(__name__)


def terminal_crash_reason(last_error: str | None) -> str:
    reason = "Worker 在最后一次尝试期间崩溃"
    return f"{reason}；上次错误：{last_error}" if last_error else reason


class Worker:
    def __init__(
        self, settings: Settings, owner: str | None = None, lease_seconds: int = 10
    ) -> None:
        self.settings = settings
        self.owner = owner or str(uuid.uuid4())
        self.lease_seconds = lease_seconds
        self.stop_event = threading.Event()
        self.version = os.getenv("PDL_WORKER_VERSION", "dev")
        self.engine = create_engine(settings.pg_dsn)

    def close(self) -> None:
        self.heartbeat(status="stopped")
        self.engine.dispose()

    def heartbeat(self, current_job_id=None, status="running") -> None:
        try:
            now = datetime.now(UTC)
            with Session(self.engine) as session:
                session.execute(
                    insert(WorkerHeartbeat)
                    .values(
                        worker_id=self.owner,
                        last_seen_at=now,
                        current_job_id=current_job_id,
                        version=self.version,
                        status=status,
                    )
                    .on_conflict_do_update(
                        index_elements=["worker_id"],
                        set_={
                            "last_seen_at": now,
                            "current_job_id": current_job_id,
                            "version": self.version,
                            "status": status,
                        },
                    )
                )
                session.commit()
        except Exception as error:
            logger.warning(
                "worker heartbeat failed worker_id=%s error_type=%s",
                self.owner,
                type(error).__name__,
            )

    def claim(self) -> IngestJob | None:
        now = datetime.now(UTC)
        with Session(self.engine, expire_on_commit=False) as session:
            job = session.scalar(
                select(IngestJob)
                .where(
                    (IngestJob.status == "queued") & (IngestJob.attempts < IngestJob.max_attempts)
                    | ((IngestJob.status == "running") & (IngestJob.lease_expires_at < now))
                )
                .order_by(IngestJob.created_at)
                .with_for_update(skip_locked=True)
            )
            if not job:
                return None
            if job.status == "running" and job.attempts >= job.max_attempts:
                job.status = "failed"
                job.last_error = terminal_crash_reason(job.last_error)
                version = session.get(DocumentVersion, job.document_version_id)
                if version:
                    version.status = "failed"
                    document = session.get(Document, version.document_id)
                    if document:
                        document.failure_reason = job.last_error
                        if (
                            document.current_version is None
                            or document.current_version == version.version
                        ):
                            document.status = "failed"
                session.commit()
                return self.claim()
            job.status = "running"
            job.lease_owner = self.owner
            job.lease_expires_at = now + timedelta(seconds=self.lease_seconds)
            job.attempts += 1
            session.commit()
            return job

    def renew(self, job_id: uuid.UUID) -> bool:
        with Session(self.engine) as session:
            result = session.execute(
                update(IngestJob)
                .where(
                    IngestJob.id == job_id,
                    IngestJob.status == "running",
                    IngestJob.lease_owner == self.owner,
                )
                .values(lease_expires_at=datetime.now(UTC) + timedelta(seconds=self.lease_seconds))
            )
            session.commit()
            if result.rowcount == 1:
                self.heartbeat(job_id)
            return result.rowcount == 1

    def finish(self, job_id: uuid.UUID) -> None:
        with Session(self.engine) as session:
            session.execute(
                update(IngestJob)
                .where(IngestJob.id == job_id, IngestJob.lease_owner == self.owner)
                .values(status="done", lease_owner=None, lease_expires_at=None, last_error=None)
            )
            session.commit()

    def fail(self, job: IngestJob, error: Exception) -> None:
        with Session(self.engine) as session:
            permanent = job.attempts >= job.max_attempts
            status = "failed" if permanent else "queued"
            session.execute(
                update(IngestJob)
                .where(IngestJob.id == job.id, IngestJob.lease_owner == self.owner)
                .values(
                    status=status,
                    lease_owner=None,
                    lease_expires_at=None,
                    last_error=str(error)[:2000],
                )
            )
            if permanent:
                version = session.get(DocumentVersion, job.document_version_id)
                if version:
                    version.status = "failed"
                    document = session.get(Document, version.document_id)
                    if document:
                        document.failure_reason = str(error)[:2000]
                        if (
                            document.current_version is None
                            or document.current_version == version.version
                        ):
                            document.status = "failed"
            session.commit()

    def run_once(self, processor: Callable[[IngestJob], None]) -> bool:
        self.heartbeat()
        job = self.claim()
        if not job:
            return False
        self.heartbeat(job.id)
        stop = threading.Event()

        def heartbeat() -> None:
            interval = max(0.2, self.lease_seconds / 3)
            while not stop.wait(interval):
                if not self.renew(job.id):
                    return

        thread = threading.Thread(target=heartbeat, daemon=True)
        thread.start()
        logger.info(
            "request_id=%s job_id=%s worker_id=%s ingest_started",
            job.request_id,
            job.id,
            self.owner,
        )
        try:
            processor(job)
            self.finish(job.id)
            logger.info(
                "request_id=%s job_id=%s worker_id=%s ingest_done",
                job.request_id,
                job.id,
                self.owner,
            )
        except Exception as error:
            self.fail(job, error)
            logger.exception(
                "request_id=%s job_id=%s worker_id=%s ingest_failed error_type=%s",
                job.request_id,
                job.id,
                self.owner,
                type(error).__name__,
            )
        finally:
            stop.set()
            thread.join(timeout=2)
            self.heartbeat()
        return True

    def request_stop(self) -> None:
        self.stop_event.set()

    def run_forever(
        self, processor: Callable[[IngestJob], None], poll_seconds: float = 1.0
    ) -> None:
        try:
            while not self.stop_event.is_set():
                if not self.run_once(processor):
                    self.stop_event.wait(poll_seconds)
        finally:
            self.close()


def persist_chunks(
    session: Session,
    version_id: uuid.UUID,
    kb_id: uuid.UUID,
    contents: Sequence[str],
    embeddings: Sequence[Sequence[float]],
) -> None:
    for index, (content, embedding) in enumerate(zip(contents, embeddings, strict=True)):
        session.execute(
            insert(DocumentChunk)
            .values(
                id=uuid.uuid5(uuid.NAMESPACE_URL, f"{version_id}:{index}:{content}"),
                document_version_id=version_id,
                kb_id=kb_id,
                chunk_index=index,
                content=content,
                content_hash=__import__("hashlib").sha256(content.encode("utf-8")).hexdigest(),
                token_count=max(1, len(content) // 2),
                embedding=embedding,
            )
            .on_conflict_do_nothing(constraint="uq_document_chunk_idempotency")
        )


if __name__ == "__main__":
    import argparse
    import signal

    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")

    from app.config import get_settings
    from app.evaluation_worker import EvaluationWorker
    from app.ingestion.service import IngestionService

    parser = argparse.ArgumentParser()
    parser.add_argument("--once", action="store_true")
    parser.add_argument("--lease-seconds", type=int, default=10)
    parser.add_argument("--owner")
    args = parser.parse_args()
    worker = Worker(get_settings(), owner=args.owner, lease_seconds=args.lease_seconds)
    service = IngestionService(get_settings())
    evaluation_worker = EvaluationWorker(
        get_settings(), args.owner or worker.owner, heartbeat=worker.heartbeat
    )

    def stop_worker(*_):
        worker.request_stop()

    signal.signal(signal.SIGTERM, stop_worker)
    signal.signal(signal.SIGINT, stop_worker)
    try:
        if args.once:
            if not worker.run_once(service.process):
                evaluation_worker.run_once()
        else:
            while not worker.stop_event.is_set():
                try:
                    processed = worker.run_once(service.process)
                    if not processed:
                        processed = evaluation_worker.run_once()
                except Exception as error:
                    logger.exception(
                        "worker_id=%s worker_loop_error error_type=%s",
                        worker.owner,
                        type(error).__name__,
                    )
                    processed = False
                if not processed:
                    worker.stop_event.wait(1)
    finally:
        worker.request_stop()
        evaluation_worker.close()
        service.close()
        worker.close()

import logging
import shutil
from datetime import UTC, datetime, timedelta
from urllib.parse import urlsplit

from minio import Minio
from sqlalchemy import create_engine, select, text
from sqlalchemy.orm import Session

from app.config import Settings
from app.models import EvaluationRun, IngestJob, OperationAlert, WorkerHeartbeat
from app.provider_state import provider_snapshots

logger = logging.getLogger(__name__)


def check_postgres(settings: Settings) -> None:
    engine = create_engine(settings.pg_dsn, pool_pre_ping=True, connect_args={"connect_timeout": 3})
    try:
        with engine.connect() as connection:
            connection.execute(text("SELECT 1"))
    finally:
        engine.dispose()


def check_minio(settings: Settings) -> None:
    parsed = urlsplit(settings.minio_endpoint)
    client = Minio(
        parsed.netloc,
        access_key=settings.minio_access_key,
        secret_key=settings.minio_secret_key,
        secure=parsed.scheme == "https",
    )
    if not client.bucket_exists(settings.minio_bucket):
        raise RuntimeError("bucket unavailable")


def alert(category, object_id, request_id=None, job_id=None, worker_id=None, message=""):
    return {
        "category": category,
        "object_id": str(object_id),
        "request_id": request_id,
        "job_id": str(job_id) if job_id else None,
        "worker_id": worker_id,
        "message": message,
    }


def run_health_report(settings: Settings) -> dict:
    checks = {}
    alerts = []
    details = {}
    for name, check in (("postgres", check_postgres), ("minio", check_minio)):
        try:
            check(settings)
            checks[name] = "ok"
        except Exception as error:
            logger.warning("%s health check failed: %s", name, type(error).__name__)
            checks[name] = "unavailable"
    try:
        usage = shutil.disk_usage(settings.health_disk_path)
        free_mb = int(usage.free / 1024 / 1024)
        details["disk_free_mb"] = free_mb
        details["disk_total_mb"] = int(usage.total / 1024 / 1024)
        checks["disk"] = "ok" if free_mb >= settings.health_disk_min_free_mb else "low_space"
        if checks["disk"] != "ok":
            alerts.append(alert("disk", settings.health_disk_path, message="磁盘可用空间低于阈值"))
    except OSError as error:
        checks["disk"] = "unavailable"
        logger.warning("disk health check failed: %s", type(error).__name__)
    if checks["postgres"] == "ok":
        engine = create_engine(settings.pg_dsn)
        with Session(engine) as session:
            now = datetime.now(UTC)
            cutoff = now - timedelta(seconds=settings.worker_heartbeat_timeout_seconds)
            workers = session.scalars(
                select(WorkerHeartbeat).where(WorkerHeartbeat.status == "running")
            ).all()
            fresh = [item for item in workers if item.last_seen_at >= cutoff]
            checks["worker"] = "ok" if fresh else ("stale" if workers else "missing")
            details["workers"] = [
                {
                    "worker_id": item.worker_id,
                    "last_seen_at": item.last_seen_at.isoformat(),
                    "current_job_id": str(item.current_job_id) if item.current_job_id else None,
                    "version": item.version,
                }
                for item in workers
            ]
            for item in workers:
                if item.last_seen_at < cutoff:
                    alerts.append(
                        alert(
                            "worker",
                            item.worker_id,
                            job_id=item.current_job_id,
                            worker_id=item.worker_id,
                            message="Worker 心跳超时",
                        )
                    )
            failed_ingests = session.scalars(
                select(IngestJob).where(IngestJob.status == "failed").limit(20)
            ).all()
            failed_evaluations = session.scalars(
                select(EvaluationRun).where(EvaluationRun.status == "failed").limit(20)
            ).all()
            failed_cleanups = session.execute(
                text("SELECT id, request_id FROM cleanup_task WHERE status='failed' LIMIT 20")
            ).all()
            for job in failed_ingests:
                alerts.append(
                    alert(
                        "ingest",
                        job.id,
                        request_id=job.request_id,
                        job_id=job.id,
                        message="摄取任务失败",
                    )
                )
            for run in failed_evaluations:
                alerts.append(
                    alert(
                        "evaluation",
                        run.id,
                        request_id=run.request_id,
                        job_id=run.id,
                        message="评测任务失败",
                    )
                )
            for task_id, request_id in failed_cleanups:
                alerts.append(
                    alert(
                        "cleanup_task",
                        task_id,
                        request_id=request_id,
                        job_id=task_id,
                        message="清理任务失败",
                    )
                )
            checks["failed_tasks"] = (
                "failed" if failed_ingests or failed_evaluations or failed_cleanups else "ok"
            )
            persistent = session.scalars(
                select(OperationAlert).where(OperationAlert.status == "active").limit(50)
            ).all()
            for item in persistent:
                alerts.append(
                    alert(
                        item.category,
                        item.object_id,
                        request_id=item.request_id,
                        job_id=item.job_id,
                        worker_id=item.worker_id,
                        message=item.message,
                    )
                )
            checks["backup"] = (
                "failed" if any(item.category == "backup" for item in persistent) else "ok"
            )
        engine.dispose()
    else:
        checks.update({"worker": "unknown", "failed_tasks": "unknown", "backup": "unknown"})
    providers = provider_snapshots(settings)
    details["providers"] = providers
    checks["chat_provider"] = providers["chat"]["status"]
    checks["embedding_provider"] = providers["embedding"]["status"]
    for item in alerts:
        logger.warning(
            "alert category=%s object_id=%s request_id=%s job_id=%s worker_id=%s",
            item["category"],
            item["object_id"],
            item["request_id"],
            item["job_id"],
            item["worker_id"],
        )
    return {"checks": checks, "alerts": alerts[:100], "details": details}


def run_health_checks(settings: Settings) -> dict[str, str]:
    return run_health_report(settings)["checks"]

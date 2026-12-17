import logging
import uuid
from datetime import UTC, datetime

from sqlalchemy import create_engine, or_, select
from sqlalchemy.orm import Session

from app.config import Settings
from app.evaluation import EvaluationService
from app.golden import bind_expected_chunks
from app.models import EvaluationDataset, EvaluationRun

logger = logging.getLogger(__name__)


class EvaluationWorker:
    def __init__(self, settings: Settings, owner: str, heartbeat=None) -> None:
        self.settings = settings
        self.owner = owner
        self.heartbeat = heartbeat or (lambda *args, **kwargs: None)
        self.engine = create_engine(settings.pg_dsn)
        self.service = EvaluationService(settings, owner)

    def close(self) -> None:
        self.service.close()
        self.engine.dispose()

    def run_once(self) -> bool:
        with Session(self.engine) as session:
            run = session.scalar(
                select(EvaluationRun)
                .where(
                    EvaluationRun.dataset_id.is_not(None),
                    EvaluationRun.status.in_(("queued", "running")),
                    or_(
                        EvaluationRun.lease_expires_at.is_(None),
                        EvaluationRun.lease_expires_at < datetime.now(UTC),
                        EvaluationRun.lease_owner == self.owner,
                    ),
                )
                .order_by(EvaluationRun.created_at)
                .with_for_update(skip_locked=True)
            )
            if not run:
                return False
            run_id = run.id
        self.heartbeat(run_id)
        logger.info(
            "request_id=%s evaluation_id=%s worker_id=%s evaluation_started",
            run.request_id,
            run_id,
            self.owner,
        )
        if not self.service.claim(run_id, lease_seconds=30):
            return True
        while True:
            with Session(self.engine) as session:
                run = session.get(EvaluationRun, run_id)
                dataset = session.get(EvaluationDataset, run.dataset_id)
                space_id = uuid.UUID(run.config_snapshot["embedding_space"]["id"])
                bindings = bind_expected_chunks(session, run.document_id, dataset.cases, space_id)
                cases = dataset.cases
                document_id = run.document_id
            if not self.service.claim(run_id, lease_seconds=30):
                break
            self.heartbeat(run_id)
            if not self.service.run_next(run_id, cases, document_id, bindings):
                break
        with Session(self.engine) as session:
            run = session.get(EvaluationRun, run_id)
            logger.info(
                "request_id=%s evaluation_id=%s worker_id=%s evaluation_finished status=%s",
                run.request_id,
                run.id,
                self.owner,
                run.status,
            )
        self.heartbeat()
        return True

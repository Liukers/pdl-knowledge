import argparse
import uuid

from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.models import OperationAlert


def record_alert(category, object_id, status, request_id="", job_id="", worker_id="", message=""):
    settings = get_settings()
    engine = create_engine(settings.pg_dsn)
    with Session(engine) as session:
        existing = session.scalars(
            select(OperationAlert).where(
                OperationAlert.category == category,
                OperationAlert.object_id == object_id,
                OperationAlert.status == "active",
            )
        ).all()
        if status == "resolved":
            for item in existing:
                item.status = "resolved"
        elif not existing:
            session.add(
                OperationAlert(
                    id=uuid.uuid4(),
                    category=category,
                    object_id=object_id,
                    request_id=request_id or None,
                    job_id=job_id or None,
                    worker_id=worker_id or None,
                    message=message[:500] or "运维任务失败",
                )
            )
        session.commit()
    engine.dispose()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("record")
    parser.add_argument("--category", required=True)
    parser.add_argument("--object-id", required=True)
    parser.add_argument("--status", choices=("failed", "resolved"), default="failed")
    parser.add_argument("--request-id", default="")
    parser.add_argument("--job-id", default="")
    parser.add_argument("--worker-id", default="")
    parser.add_argument("--message", default="")
    args = parser.parse_args()
    record_alert(
        args.category,
        args.object_id,
        args.status,
        args.request_id,
        args.job_id,
        args.worker_id,
        args.message,
    )


if __name__ == "__main__":
    main()

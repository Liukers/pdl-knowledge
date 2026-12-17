import hashlib
import json
import os
import time
import uuid
from pathlib import Path

import httpx
from app.config import get_settings
from app.embedding_runtime import active_embedding_space
from app.golden import bind_expected_chunks
from app.models import EvaluationDataset, EvaluationRun
from sqlalchemy import create_engine, select, text
from sqlalchemy.orm import Session

BASE = "http://api:8080"
manifest = json.loads(Path("/tmp/recall-candidate.json").read_text())
settings = get_settings()
engine = create_engine(settings.pg_dsn)
kb_id = None
dataset_ids = []


def login():
    with httpx.Client(timeout=30) as client:
        captcha = client.get(BASE + "/api/v1/system/captcha").json()["data"]["captchaId"]
        result = client.post(
            BASE + "/api/v1/system/login",
            json={
                "username": "admin",
                "password": "admin123",
                "captchaId": captcha,
                "captchaCode": "0000",
            },
        ).json()
        assert result["code"] == 200, result
        return result["data"]["token"]


def wait_document(client, headers, document_id):
    for _ in range(180):
        items = client.get(
            BASE + f"/api/v1/knowledge-bases/{kb_id}/documents", headers=headers
        ).json()["items"]
        document = next(item for item in items if item["id"] == document_id)
        if document["status"] == "ready":
            return document
        if document["status"] == "failed":
            raise AssertionError(document)
        time.sleep(0.5)
    raise AssertionError("评测文档未及时就绪")


def wait_run(client, headers, run_id):
    for _ in range(240):
        detail = client.get(BASE + f"/api/v1/evaluations/{run_id}", headers=headers).json()
        if detail["status"] in ("done", "failed"):
            return detail
        time.sleep(1)
    raise AssertionError("评测未及时完成")


def cleanup_datasets():
    if not dataset_ids:
        return
    with Session(engine) as session:
        for dataset_id in dataset_ids:
            runs = session.scalars(
                select(EvaluationRun).where(EvaluationRun.dataset_id == dataset_id)
            ).all()
            for run in runs:
                session.delete(run)
            session.flush()
            dataset = session.get(EvaluationDataset, dataset_id)
            if dataset:
                session.delete(dataset)
            session.flush()
        session.commit()


try:
    token = login()
    headers = {"Authorization": "Bearer " + token}
    with httpx.Client(timeout=90) as client:
        kb_id = client.post(
            BASE + "/api/v1/knowledge-bases",
            headers=headers,
            json={"name": manifest["candidate"] + "-recall", "description": "公开检索评测"},
        ).json()["id"]
        datasets = []
        for role, source_name, golden_name, version in (
            (
                "frozen_tuning_set",
                "golden-source.md",
                "questions.json",
                manifest["golden"]["version"],
            ),
            (
                "independent_review_set",
                "review-source.md",
                "review.json",
                manifest["candidate"] + "-independent-review-v1",
            ),
        ):
            source = Path("/tmp/recall-" + source_name).read_bytes()
            cases = json.loads(Path("/tmp/recall-" + golden_name).read_text())
            uploaded = client.post(
                BASE + f"/api/v1/knowledge-bases/{kb_id}/documents",
                headers={**headers, "Idempotency-Key": manifest["candidate"] + "-" + role},
                files={"file": (source_name, source, "text/markdown")},
            ).json()
            document_id = uploaded["document_id"]
            document = wait_document(client, headers, document_id)
            dataset = client.post(
                BASE + "/api/v1/evaluation-datasets",
                headers=headers,
                json={
                    "kb_id": kb_id,
                    "document_id": document_id,
                    "version": version,
                    "cases": cases,
                },
            ).json()
            dataset_id = uuid.UUID(dataset["id"])
            dataset_ids.append(dataset_id)
            with Session(engine) as session:
                space = active_embedding_space(session)
                bindings = bind_expected_chunks(session, uuid.UUID(document_id), cases, space.id)
            created = client.post(
                BASE + "/api/v1/evaluations",
                headers=headers,
                json={"dataset_id": str(dataset_id)},
            ).json()
            detail = wait_run(client, headers, created["id"])
            datasets.append(
                {
                    "role": role,
                    "document_content_sha256": hashlib.sha256(source).hexdigest(),
                    "document_version": document["current_version"],
                    "golden_raw_sha256": hashlib.sha256(
                        Path("/tmp/recall-" + golden_name).read_bytes()
                    ).hexdigest(),
                    "golden_canonical_sha256": hashlib.sha256(
                        json.dumps(cases, ensure_ascii=False, sort_keys=True).encode()
                    ).hexdigest(),
                    "dataset_content_sha256": dataset["content_sha256"],
                    "stable_bindings": bindings,
                    "status": detail["status"],
                    "config_snapshot": detail["config_snapshot"],
                    "metrics": detail["metrics"],
                    "results": [
                        {
                            "case_id": item["case_id"],
                            "question": item["question"],
                            "status": item["status"],
                            "hit": item["hit"],
                            "outcome": item["outcome"],
                            "expected_chunk_ids": bindings.get(item["case_id"], []),
                            "actual_top5_chunk_ids": item["top_chunk_ids"],
                            "error": item["error"],
                        }
                        for item in detail["results"]
                    ],
                }
            )
        with Session(engine) as session:
            alembic_revision = session.execute(
                text("SELECT version_num FROM alembic_version")
            ).scalar()
        output = {
            "candidate": manifest["candidate"],
            "source_commit": os.environ["RECALL_SOURCE_COMMIT"],
            "alembic_revision": alembic_revision,
            "image_digests": {},
            "datasets": datasets,
        }
        Path("/tmp/recall-runtime.json").write_text(json.dumps(output, ensure_ascii=False))
        client.delete(BASE + f"/api/v1/knowledge-bases/{kb_id}", headers=headers)
        kb_id = None
    cleanup_datasets()
    dataset_ids = []
finally:
    cleanup_datasets()
    if kb_id:
        with httpx.Client(timeout=30) as client:
            client.delete(
                BASE + f"/api/v1/knowledge-bases/{kb_id}",
                headers={"Authorization": "Bearer " + login()},
            )
    engine.dispose()

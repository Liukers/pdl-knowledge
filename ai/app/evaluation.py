import time
import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

from app.citations import validate_citations
from app.config import Settings
from app.embedding_runtime import active_embedding_space, embedding_provider_for_space
from app.models import Document, EmbeddingSpace, EvaluationResult, EvaluationRun
from app.outcome import Threshold, outcome_for
from app.providers.openai_chat import OpenAICompatibleChatProvider
from app.retrieval import retrieve


def calculate_metrics(results: list[EvaluationResult]) -> dict:
    answerable = [item for item in results if item.hit is not None]
    rejected = [item for item in results if item.hit is None]
    citations = [item for item in answerable if item.outcome == "answered"]
    latencies = [item.latency_ms for item in results if item.latency_ms is not None]
    first_latencies = [
        item.first_token_latency_ms for item in results if item.first_token_latency_ms is not None
    ]
    return {
        "recall_at_5": sum(bool(item.hit) for item in answerable) / len(answerable)
        if answerable
        else 0,
        "rejection_rate": sum(item.outcome == "no_evidence" for item in rejected) / len(rejected)
        if rejected
        else 0,
        "citation_mapping_rate": sum(bool(item.citation_correct) for item in citations)
        / len(citations)
        if citations
        else 1,
        "avg_latency_ms": sum(latencies) / len(latencies) if latencies else 0,
        "avg_first_token_latency_ms": sum(first_latencies) / len(first_latencies)
        if first_latencies
        else 0,
        "prompt_tokens": sum(item.prompt_tokens or 0 for item in results),
        "completion_tokens": sum(item.completion_tokens or 0 for item in results),
        "embedding_tokens": sum(item.embedding_tokens or 0 for item in results),
    }


class EvaluationService:
    def __init__(self, settings: Settings, owner: str) -> None:
        self.settings = settings
        self.owner = owner
        self.engine = create_engine(settings.pg_dsn)

    def close(self):
        self.engine.dispose()

    def create_run(
        self,
        cases: list[dict],
        snapshot: dict,
        space_id: uuid.UUID | None = None,
        dataset_id: uuid.UUID | None = None,
        document_id: uuid.UUID | None = None,
        created_by: int | None = None,
        request_id: str = "",
    ) -> uuid.UUID:
        run_id = uuid.uuid4()
        with Session(self.engine) as session:
            space = (
                session.get(EmbeddingSpace, space_id)
                if space_id
                else active_embedding_space(session)
            )
            if not space:
                raise ValueError("评测向量空间不存在")
            snapshot = {
                **snapshot,
                "embedding_space": {
                    "id": str(space.id),
                    "generation": space.generation,
                    "provider": space.provider,
                    "model": space.model,
                    "dimensions": space.dimensions,
                    "similarity_threshold": space.similarity_threshold,
                },
            }
            session.add(
                EvaluationRun(
                    id=run_id,
                    config_snapshot=snapshot,
                    status="queued",
                    metrics={},
                    dataset_id=dataset_id,
                    document_id=document_id,
                    created_by=created_by,
                    request_id=request_id,
                )
            )
            session.flush()
            for case in cases:
                session.add(
                    EvaluationResult(
                        id=uuid.uuid4(), run_id=run_id, case_id=case["id"], status="pending"
                    )
                )
            session.commit()
        return run_id

    def claim(self, run_id: uuid.UUID, lease_seconds=10) -> bool:
        now = datetime.now(UTC)
        with Session(self.engine) as session:
            run = session.get(EvaluationRun, run_id)
            if run.status not in ("queued", "running"):
                return False
            if (
                run.lease_expires_at
                and run.lease_expires_at >= now
                and run.lease_owner != self.owner
            ):
                return False
            run.status = "running"
            run.lease_owner = self.owner
            run.lease_expires_at = now + timedelta(seconds=lease_seconds)
            session.commit()
            return True

    def run_next(
        self, run_id: uuid.UUID, cases: list[dict], document_id: uuid.UUID, bindings: dict
    ) -> bool:
        case_map = {case["id"]: case for case in cases}
        with Session(self.engine) as session:
            result = session.scalar(
                select(EvaluationResult)
                .where(EvaluationResult.run_id == run_id, EvaluationResult.status == "pending")
                .order_by(EvaluationResult.case_id)
            )
            if not result:
                self._finish(session, run_id)
                return False
            case = case_map[result.case_id]
            run = session.get(EvaluationRun, run_id)
            space_id = uuid.UUID(run.config_snapshot["embedding_space"]["id"])
            space = session.get(EmbeddingSpace, space_id)
            started = time.monotonic()
            embedding = embedding_provider_for_space(self.settings, space)
            chat = OpenAICompatibleChatProvider(self.settings)
            try:
                vector = embedding.embed([case["question"]])[0]
                result.embedding_tokens = embedding.last_usage.get(
                    "prompt_tokens"
                ) or embedding.last_usage.get("total_tokens")
                document = session.get(Document, document_id)
                if not document:
                    raise ValueError("评测文档不存在")
                candidates = retrieve(
                    session,
                    [document.kb_id],
                    vector,
                    top_k=8,
                    threshold=0.0,
                    space=space,
                )
                result.top_chunk_ids = [str(item.chunk.id) for item in candidates[:5]]
                expected = set(bindings.get(case["id"], []))
                threshold = Threshold(
                    space.model,
                    space.dimensions,
                    f"generation-{space.generation}",
                    space.similarity_threshold,
                )
                outcome = outcome_for(candidates, threshold)
                if case["answerable"]:
                    result.hit = bool(expected.intersection(result.top_chunk_ids))
                    if outcome == "answered":
                        context = "\n".join(
                            f"[{i + 1}] {item.chunk.content}" for i, item in enumerate(candidates)
                        )
                        first = None
                        chunks = []
                        for token in chat.stream_chat(
                            [
                                {"role": "system", "content": "只根据资料回答并用[1]引用。"},
                                {"role": "user", "content": case["question"] + "\n" + context},
                            ]
                        ):
                            if first is None:
                                first = time.monotonic()
                            chunks.append(token)
                        result.first_token_latency_ms = (
                            int((first - started) * 1000) if first else None
                        )
                        answer = "".join(chunks)
                        result.prompt_tokens = chat.last_usage.get("prompt_tokens")
                        result.completion_tokens = chat.last_usage.get("completion_tokens")
                        _, citations, invalid = validate_citations(answer, candidates)
                        result.citation_correct = (
                            bool(citations)
                            and not invalid
                            and all(
                                item["chunk_id"] in {str(c.chunk.id) for c in candidates}
                                for item in citations
                            )
                        )
                else:
                    result.hit = None
                result.outcome = outcome
                result.status = "done"
            except Exception as error:
                result.attempts += 1
                result.status = "pending" if result.attempts < 3 else "failed"
                result.error = str(error)[:1000]
            finally:
                result.latency_ms = int((time.monotonic() - started) * 1000)
                embedding.close()
                chat.close()
                session.commit()
        return True

    def _finish(self, session, run_id):
        run = session.get(EvaluationRun, run_id)
        results = session.scalars(
            select(EvaluationResult).where(EvaluationResult.run_id == run_id)
        ).all()
        run.metrics = calculate_metrics(results)
        run.status = "done" if all(item.status == "done" for item in results) else "failed"
        run.lease_owner = None
        run.lease_expires_at = None
        run.completed_at = datetime.now(UTC)
        session.commit()

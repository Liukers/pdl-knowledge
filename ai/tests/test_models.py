from app.models import Base, CleanupTask, DocumentChunk, DocumentVersion, IngestJob


def test_all_ai_domain_tables_are_mapped():
    assert set(Base.metadata.tables) == {
        "document",
        "document_version",
        "embedding_space",
        "document_chunk",
        "ingest_job",
        "internal_request",
        "cleanup_task",
        "conversation",
        "message",
        "message_feedback",
        "citation",
        "evaluation_case",
        "evaluation_dataset",
        "evaluation_run",
        "evaluation_result",
        "worker_heartbeat",
        "operation_alert",
        "debug_operation",
    }


def test_cleanup_task_is_registered_by_models_package():
    assert CleanupTask.__tablename__ == "cleanup_task"
    assert Base.metadata.tables["cleanup_task"] is CleanupTask.__table__


def test_document_version_unique_constraint():
    constraint = next(
        constraint
        for constraint in DocumentVersion.__table__.constraints
        if constraint.name == "uq_document_version_document_version"
    )
    assert [column.name for column in constraint.columns] == ["document_id", "version"]


def test_chunk_idempotency_and_vector_dimension():
    table = DocumentChunk.__table__
    constraint = next(
        constraint
        for constraint in table.constraints
        if constraint.name == "uq_document_chunk_idempotency"
    )
    assert [column.name for column in constraint.columns] == [
        "document_version_id",
        "content_hash",
        "chunk_index",
    ]
    assert table.c.embedding.type.dim == 1024
    indexes = {index.name for index in table.indexes}
    assert "ix_document_chunk_kb_version" in indexes
    assert "ix_document_chunk_space_generation" in indexes
    assert "ix_document_chunk_embedding_gen1_hnsw" in indexes
    assert "ix_document_chunk_embedding_gen2_hnsw" in indexes


def test_job_lease_index():
    index = next(
        index for index in IngestJob.__table__.indexes if index.name == "ix_ingest_job_status_lease"
    )
    assert [column.name for column in index.columns] == ["status", "lease_expires_at"]

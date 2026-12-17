import importlib.util
from pathlib import Path

from app.config import Settings
from app.prompt_versions import (
    CHAT_PROMPT_VERSION,
    EVALUATION_PROMPT_VERSION,
    REWRITE_PROMPT_VERSION,
)
from app.providers.openai_embedding import OpenAICompatibleEmbeddingProvider

ROOT = Path(__file__).resolve().parents[2]


def test_release_prompt_versions_are_explicit():
    assert CHAT_PROMPT_VERSION == "chat-v1"
    assert REWRITE_PROMPT_VERSION == "rewrite-v1"
    assert EVALUATION_PROMPT_VERSION == "evaluation-v1"


def test_embedding_payload_is_shared_with_actual_requests():
    provider = OpenAICompatibleEmbeddingProvider(
        Settings(
            service_token="test-service-token-0123456789abcdef",
            pg_dsn="postgresql+psycopg://pdl:password@localhost/pdl",
            minio_endpoint="http://localhost",
            minio_access_key="a",
            minio_secret_key="s",
            minio_bucket="b",
            embedding_model="text-embedding-v4",
            embedding_dimensions=1024,
        )
    )
    assert provider._payload(["a", "b"]) == {
        "model": "text-embedding-v4",
        "input": ["a", "b"],
        "dimensions": 1024,
        "encoding_format": "float",
    }
    provider.close()


def test_current_ai_migration_has_one_release_head():
    script = ROOT / "deploy/scripts/freeze_release_candidate.py"
    spec = importlib.util.spec_from_file_location("freeze_release_candidate", script)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    assert module.ai_head() == "20261205_0015"

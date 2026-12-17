import httpx
import pytest

from app.config import Settings
from app.providers.base import ProviderError
from app.providers.openai_embedding import OpenAICompatibleEmbeddingProvider
from app.retrieval import embed_batches


def settings():
    return Settings(
        service_token="test-service-token-0123456789abcdef",
        pg_dsn="postgresql+psycopg://pdl:password@localhost/pdl",
        minio_endpoint="http://localhost:9000",
        minio_access_key="access",
        minio_secret_key="secret",
        minio_bucket="bucket",
        embedding_base_url="https://provider.example/v1",
        embedding_api_key="test-key",
        embedding_model="text-embedding-v4",
    )


def provider_with(handler, attempts=3):
    return OpenAICompatibleEmbeddingProvider(
        settings(), max_attempts=attempts, transport=httpx.MockTransport(handler)
    )


def test_real_adapter_validates_count_order_and_dimensions():
    def handler(request):
        return httpx.Response(
            200,
            json={
                "data": [
                    {"index": 1, "embedding": [0.5] * 1024},
                    {"index": 0, "embedding": [0.25] * 1024},
                ]
            },
        )

    provider = provider_with(handler)
    vectors = provider.embed(["甲", "乙"])
    assert vectors[0][0] == 0.25 and vectors[1][0] == 0.5


@pytest.mark.parametrize(
    "payload",
    [
        {},
        {"data": [{"index": 0, "embedding": [1.0] * 768}]},
        {"data": [{"index": 0, "embedding": [1.0] * 1024}]},
    ],
)
def test_real_adapter_rejects_invalid_payloads(payload):
    provider = provider_with(lambda request: httpx.Response(200, json=payload), attempts=1)
    with pytest.raises(ProviderError):
        provider.embed(["甲", "乙"])


def test_real_adapter_rejects_wrong_dimension():
    provider = provider_with(
        lambda request: httpx.Response(
            200, json={"data": [{"index": 0, "embedding": [1.0] * 768}]}
        ),
        attempts=1,
    )
    with pytest.raises(ProviderError) as error:
        provider.embed(["甲"])
    assert error.value.code == "PROVIDER_INVALID_DIMENSIONS"


def test_real_adapter_retries_429_with_limit(monkeypatch):
    monkeypatch.setattr("app.providers.openai_embedding.time.sleep", lambda _: None)
    calls = []

    def handler(request):
        calls.append(request)
        return httpx.Response(429, json={"error": "limited"})

    provider = provider_with(handler, attempts=2)
    with pytest.raises(ProviderError):
        provider.embed(["文本"])
    assert len(calls) == 2


def test_real_adapter_rejects_more_than_ten_before_network():
    called = []
    provider = provider_with(lambda request: called.append(request))
    with pytest.raises(ProviderError) as error:
        provider.embed(["文本"] * 11)
    assert error.value.code == "PROVIDER_BATCH_TOO_LARGE"
    assert not called


def test_real_adapter_honors_retry_after(monkeypatch):
    calls = []
    sleeps = []
    monkeypatch.setattr(
        "app.providers.openai_embedding.time.sleep", lambda value: sleeps.append(value)
    )

    def handler(request):
        calls.append(request)
        if len(calls) == 1:
            return httpx.Response(429, headers={"Retry-After": "2"}, json={"error": "limited"})
        return httpx.Response(
            200,
            json={"data": [{"index": 0, "embedding": [0.5] * 1024}]},
        )

    provider = provider_with(handler, attempts=2)
    assert len(provider.embed(["文本"])[0]) == 1024
    assert sleeps == [2.0]


def test_embed_batches_respects_character_budget_and_pacing(monkeypatch):
    sleeps = []
    monkeypatch.setattr("app.retrieval.time.sleep", lambda value: sleeps.append(value))

    class BatchProvider:
        def __init__(self):
            self.calls = []

        def embed(self, texts):
            self.calls.append(list(texts))
            return [[0.5]] * len(texts)

    provider = BatchProvider()
    vectors = embed_batches(provider, ["甲" * 5000, "乙" * 4000, "丙" * 3000, "丁", "戊" * 2000])
    assert [len(batch) for batch in provider.calls] == [1, 3, 1]
    assert len(vectors) == 5
    assert sleeps == [0.25, 0.25]

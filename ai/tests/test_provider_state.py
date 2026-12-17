import httpx
import pytest

from app.config import Settings
from app.provider_state import (
    provider_not_configured_error,
    provider_snapshot,
    provider_snapshots,
    record_provider_result,
    reset_provider_results,
)
from app.providers.base import ProviderError
from app.providers.openai_chat import OpenAICompatibleChatProvider
from app.providers.openai_embedding import OpenAICompatibleEmbeddingProvider


@pytest.fixture(autouse=True)
def reset_runtime_state():
    reset_provider_results()
    yield
    reset_provider_results()


def settings_for(**overrides) -> Settings:
    values = {
        "service_token": "test-service-token-0123456789abcdef",
        "pg_dsn": "postgresql+psycopg://pdl:password@localhost/pdl",
        "minio_endpoint": "http://localhost",
        "minio_access_key": "a",
        "minio_secret_key": "s",
        "minio_bucket": "b",
        "chat_base_url": "https://provider.internal/v1",
        "chat_api_key": "custom-legal-key",
        "chat_model": "custom-chat-model",
        "embedding_base_url": "https://provider.internal/v1",
        "embedding_api_key": "e",
        "embedding_model": "custom-embedding-model",
    }
    values.update(overrides)
    return Settings(**values)


@pytest.mark.parametrize("kind", ["chat", "embedding"])
def test_not_configured_and_placeholder_states(kind):
    empty = settings_for(**{f"{kind}_api_key": ""})
    snapshot = provider_snapshot(empty, kind)
    assert snapshot["status"] == "not_configured"
    assert f"PDL_{kind.upper()}_API_KEY" in snapshot["reason"]
    assert "deploy/.env" in snapshot["guidance"]
    for placeholder in ("your-api-key", "sk-xxx", "${PROVIDER_KEY}", "change-me"):
        configured = settings_for(**{f"{kind}_api_key": placeholder})
        assert provider_snapshot(configured, kind)["status"] == "placeholder"
    assert provider_not_configured_error(provider_snapshots(empty))[0] == "PROVIDER_NOT_CONFIGURED"


def test_custom_keys_have_no_fixed_length_rule_and_real_calls_control_availability():
    settings = settings_for()
    assert provider_snapshot(settings, "chat")["status"] == "configured_unverified"
    assert provider_snapshot(settings, "embedding")["status"] == "configured_unverified"
    record_provider_result("chat", False, "PROVIDER_HTTP_ERROR")
    unavailable = provider_snapshot(settings, "chat")
    assert unavailable["status"] == "unavailable"
    assert unavailable["reason"] == "最近一次真实请求失败（PROVIDER_HTTP_ERROR）"
    record_provider_result("chat", True)
    assert provider_snapshot(settings, "chat")["status"] == "available"
    assert provider_snapshot(settings_for(chat_api_key="x"), "chat")["status"] == "available"
    record_provider_result("chat", False, "credential-should-not-be-returned")
    assert "credential-should-not-be-returned" not in str(provider_snapshot(settings, "chat"))


def test_real_adapters_record_success_and_failure_without_exposing_credentials():
    secret = "custom-secret-never-return"
    settings = settings_for(chat_api_key=secret, embedding_api_key=secret)
    chat = OpenAICompatibleChatProvider(
        settings,
        transport=httpx.MockTransport(lambda request: httpx.Response(200, text="data: [DONE]\n\n")),
    )
    assert list(chat.stream_chat([{"role": "user", "content": "ping"}])) == []
    assert provider_snapshot(settings, "chat")["status"] == "available"
    failing_chat = OpenAICompatibleChatProvider(
        settings, transport=httpx.MockTransport(lambda request: httpx.Response(401))
    )
    with pytest.raises(ProviderError):
        list(failing_chat.stream_chat([{"role": "user", "content": "ping"}]))
    failed = provider_snapshot(settings, "chat")
    assert failed["status"] == "unavailable"
    assert secret not in str(failed)

    embedding = OpenAICompatibleEmbeddingProvider(
        settings, transport=httpx.MockTransport(lambda request: httpx.Response(401))
    )
    with pytest.raises(ProviderError):
        embedding.embed(["ping"])
    assert provider_snapshot(settings, "embedding")["status"] == "unavailable"
    reset_provider_results()
    assert embedding.embed([]) == []
    assert provider_snapshot(settings, "embedding")["status"] == "configured_unverified"
    chat.close()
    failing_chat.close()
    embedding.close()

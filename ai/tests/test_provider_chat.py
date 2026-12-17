import asyncio
import uuid
from types import SimpleNamespace

import pytest
from fastapi.responses import StreamingResponse

import app.main  # noqa: F401
from app.chat import ChatRequest, chat
from app.config import Settings
from app.provider_state import reset_provider_results


def settings_for(**overrides) -> Settings:
    values = {
        "service_token": "test-service-token-0123456789abcdef",
        "pg_dsn": "postgresql+psycopg://pdl:password@localhost/pdl",
        "minio_endpoint": "http://localhost",
        "minio_access_key": "a",
        "minio_secret_key": "s",
        "minio_bucket": "b",
        "chat_base_url": "https://provider.internal/v1",
        "chat_api_key": "custom-chat-key",
        "chat_model": "custom-chat",
        "embedding_base_url": "https://provider.internal/v1",
        "embedding_api_key": "custom-embedding-key",
        "embedding_model": "custom-embedding",
    }
    values.update(overrides)
    return Settings(**values)


class EmptySession:
    def __enter__(self):
        return self

    def __exit__(self, *_args):
        return None

    def scalars(self, _query):
        return SimpleNamespace(all=lambda: [])


@pytest.mark.parametrize(
    ("kind", "secret"),
    [("chat", "chat-secret-not-returned"), ("embedding", "embedding-secret-not-returned")],
)
def test_not_configured_chat_returns_actionable_sse_without_calling_provider(
    monkeypatch, kind, secret
):
    reset_provider_results()
    settings = (
        settings_for(chat_api_key="", embedding_api_key=secret)
        if kind == "chat"
        else settings_for(chat_api_key=secret, embedding_api_key="your-api-key")
    )
    monkeypatch.setattr("app.chat.get_settings", lambda: settings)
    monkeypatch.setattr("app.chat.db_session", lambda _settings: EmptySession())
    monkeypatch.setattr("app.chat.owned_conversation", lambda *_args: None)
    monkeypatch.setattr("app.chat.active_embedding_space", lambda _session: SimpleNamespace())
    request = SimpleNamespace(state=SimpleNamespace(request_id="request-id"))
    payload = ChatRequest(
        conversation_id=uuid.uuid4(),
        user_id=1,
        question="测试问题",
        authorized_kb_ids=[],
        assistant_message_id=uuid.uuid4(),
    )
    response = chat(payload, request)
    assert isinstance(response, StreamingResponse)

    async def collect():
        return "".join([chunk async for chunk in response.body_iterator])

    body = asyncio.run(collect())
    assert "event: error" in body
    assert "PROVIDER_NOT_CONFIGURED" in body
    assert "deploy/.env" in body and "重启 AI 服务" in body
    assert secret not in body
    reset_provider_results()

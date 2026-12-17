import httpx
import pytest

from app.config import Settings
from app.providers.base import ProviderError
from app.providers.openai_chat import OpenAICompatibleChatProvider


def provider(handler):
    settings = Settings(
        service_token="test-service-token-0123456789abcdef",
        pg_dsn="postgresql+psycopg://pdl:password@localhost/pdl",
        minio_endpoint="http://localhost",
        minio_access_key="a",
        minio_secret_key="s",
        minio_bucket="b",
        chat_base_url="https://chat.example/v1",
        chat_api_key="key",
        chat_model="model",
    )
    return OpenAICompatibleChatProvider(settings, transport=httpx.MockTransport(handler))


@pytest.mark.parametrize("status", [429, 500, 401])
def test_chat_stream_rejects_non_200(status):
    client = provider(lambda request: httpx.Response(status, json={"error": "failure"}))
    with pytest.raises(ProviderError) as error:
        list(client.stream_chat([{"role": "user", "content": "test"}]))
    assert error.value.http_status == status


def test_chat_stream_timeout():
    def handler(request):
        raise httpx.ReadTimeout("timeout")

    client = provider(handler)
    with pytest.raises(ProviderError, match="流中断"):
        list(client.stream_chat([{"role": "user", "content": "test"}]))


def test_chat_stream_interrupt_and_empty_stream():
    def interrupted(request):
        return httpx.Response(
            200,
            text='data: {"choices":[{"delta":{"content":"partial"}}]}\n\n',
            headers={"connection": "close"},
        )

    client = provider(interrupted)
    assert list(client.stream_chat([{"role": "user", "content": "test"}])) == ["partial"]
    empty = provider(lambda request: httpx.Response(200, text="data: [DONE]\n\n"))
    assert list(empty.stream_chat([{"role": "user", "content": "test"}])) == []

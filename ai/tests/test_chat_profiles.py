import json

import httpx
import pytest

from app.config import Settings
from app.providers.openai_chat import OpenAICompatibleChatProvider

MESSAGES = [{"role": "user", "content": "test"}]


def make_provider(vendor: str, stream: bool, thinking="disabled", temperature=None):
    requests = []

    def handler(request):
        requests.append(request)
        if stream:
            return httpx.Response(
                200,
                text=(
                    'data: {"choices":[{"delta":{"content":"回答"}}],"usage":null}\n\n'
                    'data: {"choices":[],"usage":{"prompt_tokens":3,"completion_tokens":2}}\n\n'
                    "data: [DONE]\n\n"
                ),
            )
        return httpx.Response(
            200,
            json={
                "choices": [{"message": {"content": "回答"}}],
                "usage": {"prompt_tokens": 3, "completion_tokens": 2},
            },
        )

    settings = Settings(
        service_token="test-service-token-0123456789abcdef",
        pg_dsn="postgresql+psycopg://pdl:password@localhost/pdl",
        minio_endpoint="http://localhost",
        minio_access_key="a",
        minio_secret_key="s",
        minio_bucket="b",
        chat_base_url="https://same-host.example/v1",
        chat_api_key="key",
        chat_model="model",
        chat_vendor=vendor,
        chat_thinking_mode=thinking,
        chat_temperature=temperature,
    )
    provider = OpenAICompatibleChatProvider(settings, transport=httpx.MockTransport(handler))
    return provider, requests


def execute(provider, stream: bool):
    if stream:
        assert list(provider.stream_chat(MESSAGES)) == ["回答"]
    else:
        assert provider.complete(MESSAGES) == "回答"
    assert provider.last_usage == {"prompt_tokens": 3, "completion_tokens": 2}


@pytest.mark.parametrize("stream", [False, True])
def test_aliyun_profile_disables_thinking_without_hardcoded_temperature(stream):
    provider, requests = make_provider("aliyun", stream)
    execute(provider, stream)
    payload = json.loads(requests[0].content)
    assert payload["enable_thinking"] is False
    assert "thinking" not in payload
    assert "temperature" not in payload
    if stream:
        assert payload["stream_options"] == {"include_usage": True}
    else:
        assert "stream_options" not in payload


@pytest.mark.parametrize("stream", [False, True])
def test_deepseek_profile_uses_vendor_fields_even_on_same_url(stream):
    provider, requests = make_provider("deepseek", stream, temperature=0.2)
    execute(provider, stream)
    payload = json.loads(requests[0].content)
    assert payload["thinking"] == {"type": "disabled"}
    assert payload["temperature"] == 0.2
    assert "enable_thinking" not in payload


def test_deepseek_thinking_omits_temperature_and_aliyun_extension():
    provider, requests = make_provider("deepseek", True, thinking="enabled", temperature=0.2)
    execute(provider, True)
    payload = json.loads(requests[0].content)
    assert payload["thinking"] == {"type": "enabled"}
    assert "temperature" not in payload
    assert "enable_thinking" not in payload


def test_generic_profile_has_no_vendor_extension():
    provider, requests = make_provider("openai_compatible", False)
    execute(provider, False)
    payload = json.loads(requests[0].content)
    assert "thinking" not in payload
    assert "enable_thinking" not in payload
    assert "temperature" not in payload

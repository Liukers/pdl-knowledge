import json
from collections.abc import Iterator, Mapping, Sequence

import httpx

from app.config import Settings
from app.provider_state import record_provider_result
from app.providers.base import ChatProvider, ProviderError


class OpenAICompatibleChatProvider(ChatProvider):
    provider_mode = "real"
    quality_metrics_eligible = True

    def __init__(self, settings: Settings, transport: httpx.BaseTransport | None = None) -> None:
        self.settings = settings
        self.model = settings.chat_model
        self.last_usage = {}
        self.client = httpx.Client(
            base_url=settings.chat_base_url.rstrip("/"), timeout=60, transport=transport
        )

    def close(self) -> None:
        self.client.close()

    def _payload(self, messages, stream):
        payload = {"model": self.model, "messages": list(messages), "stream": stream}
        thinking_enabled = self.settings.chat_thinking_mode == "enabled"
        if self.settings.chat_vendor == "aliyun":
            payload["enable_thinking"] = thinking_enabled
        elif self.settings.chat_vendor == "deepseek":
            payload["thinking"] = {"type": "enabled" if thinking_enabled else "disabled"}
        if self.settings.chat_temperature is not None and not thinking_enabled:
            payload["temperature"] = self.settings.chat_temperature
        if stream:
            payload["stream_options"] = {"include_usage": True}
        else:
            payload["max_tokens"] = 200
        return payload

    def complete(self, messages: Sequence[Mapping[str, str]]) -> str:
        try:
            content = self._complete(messages)
        except ProviderError as error:
            record_provider_result("chat", False, error.code)
            raise
        except Exception:
            record_provider_result("chat", False)
            raise
        record_provider_result("chat", True)
        return content

    def _complete(self, messages: Sequence[Mapping[str, str]]) -> str:
        response = self.client.post(
            "/chat/completions",
            headers={"Authorization": "Bearer " + self.settings.chat_api_key},
            json=self._payload(messages, False),
        )
        if response.status_code != 200:
            raise ProviderError(
                "PROVIDER_HTTP_ERROR",
                f"Chat 上游 HTTP {response.status_code}",
                response.status_code,
                response.status_code == 429,
            )
        payload = response.json()
        self.last_usage = payload.get("usage") or {}
        choices = payload.get("choices") or []
        if not choices:
            raise ProviderError("PROVIDER_EMPTY_RESPONSE", "Chat 返回为空")
        return (choices[0].get("message") or {}).get("content") or ""

    def stream_chat(self, messages: Sequence[Mapping[str, str]]) -> Iterator[str]:
        try:
            yield from self._stream_chat(messages)
        except ProviderError as error:
            record_provider_result("chat", False, error.code)
            raise
        except Exception:
            record_provider_result("chat", False)
            raise
        record_provider_result("chat", True)

    def _stream_chat(self, messages: Sequence[Mapping[str, str]]) -> Iterator[str]:
        try:
            with self.client.stream(
                "POST",
                "/chat/completions",
                headers={"Authorization": "Bearer " + self.settings.chat_api_key},
                json=self._payload(messages, True),
            ) as response:
                if response.status_code != 200:
                    raise ProviderError(
                        "PROVIDER_HTTP_ERROR",
                        f"Chat 上游 HTTP {response.status_code}",
                        response.status_code,
                        response.status_code == 429,
                    )
                for line in response.iter_lines():
                    if not line.startswith("data:"):
                        continue
                    data = line[5:].strip()
                    if data == "[DONE]":
                        break
                    event = json.loads(data)
                    self.last_usage = event.get("usage") or self.last_usage
                    for choice in event.get("choices") or []:
                        content = (choice.get("delta") or {}).get("content")
                        if content:
                            yield content
        except (httpx.TimeoutException, httpx.NetworkError) as error:
            raise ProviderError("PROVIDER_STREAM_INTERRUPT", "Chat 流中断") from error

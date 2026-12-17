import hashlib
import math
from collections.abc import Iterator, Mapping, Sequence
from enum import StrEnum

from app.providers.base import ChatProvider, EmbeddingProvider, ProviderError


class FakeFault(StrEnum):
    NONE = "none"
    TIMEOUT = "timeout"
    RATE_LIMIT = "rate_limit"
    NON_200 = "non_200"
    EMPTY_RESPONSE = "empty_response"
    STREAM_INTERRUPT = "stream_interrupt"
    WRONG_DIMENSIONS = "wrong_dimensions"


def raise_fault(fault: FakeFault) -> None:
    errors = {
        FakeFault.TIMEOUT: ProviderError("PROVIDER_TIMEOUT", "模拟上游超时", retryable=True),
        FakeFault.RATE_LIMIT: ProviderError("PROVIDER_RATE_LIMIT", "模拟上游限流", 429, True),
        FakeFault.NON_200: ProviderError("PROVIDER_HTTP_500", "模拟上游非 200", 500, True),
        FakeFault.EMPTY_RESPONSE: ProviderError("PROVIDER_EMPTY_RESPONSE", "模拟上游空响应"),
    }
    if fault in errors:
        raise errors[fault]


class FakeChatProvider(ChatProvider):
    provider_mode = "fake"
    model = "fake-chat-v1"
    quality_metrics_eligible = False

    def __init__(
        self,
        chunks: Sequence[str] | None = None,
        fault: FakeFault = FakeFault.NONE,
        interrupt_after: int = 1,
    ) -> None:
        self._chunks = tuple(chunks) if chunks is not None else None
        self._fault = fault
        self._interrupt_after = interrupt_after

    def stream_chat(self, messages: Sequence[Mapping[str, str]]) -> Iterator[str]:
        raise_fault(self._fault)
        if self._fault == FakeFault.WRONG_DIMENSIONS:
            raise ProviderError("PROVIDER_INVALID_RESPONSE", "Chat 不支持向量维度故障")
        chunks = self._chunks or self._deterministic_chunks(messages)
        for index, chunk in enumerate(chunks):
            if self._fault == FakeFault.STREAM_INTERRUPT and index == self._interrupt_after:
                raise ProviderError("PROVIDER_STREAM_INTERRUPT", "模拟流中断", retryable=False)
            yield chunk

    @staticmethod
    def _deterministic_chunks(messages: Sequence[Mapping[str, str]]) -> tuple[str, str]:
        content = next(
            (message["content"] for message in reversed(messages) if message.get("role") == "user"),
            "",
        )
        digest = hashlib.sha256(content.encode("utf-8")).hexdigest()[:12]
        return (f"fake-{digest}:", content)


class FakeEmbeddingProvider(EmbeddingProvider):
    provider_mode = "fake"
    model = "fake-embedding-v1"
    dimensions = 1024
    quality_metrics_eligible = False

    def __init__(self, fault: FakeFault = FakeFault.NONE, max_batch_size: int = 10) -> None:
        self._fault = fault
        self._max_batch_size = max_batch_size

    def embed(self, texts: Sequence[str]) -> list[list[float]]:
        raise_fault(self._fault)
        if self._fault == FakeFault.STREAM_INTERRUPT:
            raise ProviderError("PROVIDER_STREAM_INTERRUPT", "Embedding 不支持流中断故障")
        if len(texts) > self._max_batch_size:
            raise ProviderError("PROVIDER_BATCH_TOO_LARGE", "单批最多 10 条", 400)
        if not texts:
            return []
        dimensions = 768 if self._fault == FakeFault.WRONG_DIMENSIONS else self.dimensions
        vectors = [self._vector(text, dimensions) for text in texts]
        if dimensions != self.dimensions:
            raise ProviderError("PROVIDER_INVALID_DIMENSIONS", f"模拟错误维度 {dimensions}")
        if len(vectors) != len(texts):
            raise ProviderError("PROVIDER_INVALID_COUNT", "模拟返回数量不一致")
        return vectors

    @staticmethod
    def _vector(text: str, dimensions: int) -> list[float]:
        output = bytearray()
        counter = 0
        while len(output) < dimensions:
            output.extend(hashlib.sha256(f"{counter}:{text}".encode()).digest())
            counter += 1
        vector = [(byte / 127.5) - 1.0 for byte in output[:dimensions]]
        norm = math.sqrt(sum(value * value for value in vector)) or 1.0
        return [value / norm for value in vector]

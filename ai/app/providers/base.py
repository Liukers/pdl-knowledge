from abc import ABC, abstractmethod
from collections.abc import Iterator, Mapping, Sequence


class ProviderError(Exception):
    def __init__(
        self, code: str, message: str, http_status: int = 502, retryable: bool = False
    ) -> None:
        super().__init__(message)
        self.code = code
        self.http_status = http_status
        self.retryable = retryable


class ChatProvider(ABC):
    provider_mode: str
    model: str
    quality_metrics_eligible: bool

    @abstractmethod
    def stream_chat(self, messages: Sequence[Mapping[str, str]]) -> Iterator[str]:
        pass

    def complete(self, messages: Sequence[Mapping[str, str]]) -> str:
        return "".join(self.stream_chat(messages))


class EmbeddingProvider(ABC):
    provider_mode: str
    model: str
    dimensions: int
    quality_metrics_eligible: bool

    @abstractmethod
    def embed(self, texts: Sequence[str]) -> list[list[float]]:
        pass

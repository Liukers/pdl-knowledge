import time
from collections.abc import Sequence

import httpx

from app.config import Settings
from app.provider_state import record_provider_result
from app.providers.base import EmbeddingProvider, ProviderError


def retry_delay(response: httpx.Response, attempt: int) -> float:
    try:
        requested = float(response.headers.get("Retry-After", "0"))
    except ValueError:
        requested = 0
    return min(30.0, max(float(2**attempt), requested))


class OpenAICompatibleEmbeddingProvider(EmbeddingProvider):
    provider_mode = "real"
    quality_metrics_eligible = True

    def __init__(
        self,
        settings: Settings,
        max_attempts: int = 3,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        self.settings = settings
        self.model = settings.embedding_model
        self.dimensions = settings.embedding_dimensions
        self.max_attempts = max_attempts
        self.last_usage: dict = {}
        self.client = httpx.Client(
            base_url=settings.embedding_base_url.rstrip("/"), timeout=45, transport=transport
        )

    def close(self) -> None:
        self.client.close()

    def embed(self, texts: Sequence[str]) -> list[list[float]]:
        try:
            vectors = self._embed(texts)
        except ProviderError as error:
            record_provider_result("embedding", False, error.code)
            raise
        except Exception:
            record_provider_result("embedding", False)
            raise
        if texts:
            record_provider_result("embedding", True)
        return vectors

    def _payload(self, texts: Sequence[str]) -> dict:
        return {
            "model": self.model,
            "input": list(texts),
            "dimensions": self.dimensions,
            "encoding_format": "float",
        }

    def _embed(self, texts: Sequence[str]) -> list[list[float]]:
        if not texts:
            return []
        if len(texts) > 10:
            raise ProviderError("PROVIDER_BATCH_TOO_LARGE", "单批最多 10 条", 400)
        last_error = None
        for attempt in range(self.max_attempts):
            try:
                response = self.client.post(
                    "/embeddings",
                    headers={"Authorization": "Bearer " + self.settings.embedding_api_key},
                    json=self._payload(texts),
                )
                if response.status_code == 429 or response.status_code >= 500:
                    last_error = ProviderError(
                        "PROVIDER_UPSTREAM_ERROR",
                        f"上游 HTTP {response.status_code}",
                        response.status_code,
                        True,
                    )
                    if attempt + 1 < self.max_attempts:
                        time.sleep(retry_delay(response, attempt))
                        continue
                    raise last_error
                if response.status_code != 200:
                    raise ProviderError(
                        "PROVIDER_UPSTREAM_ERROR",
                        f"上游 HTTP {response.status_code}",
                        response.status_code,
                    )
                return self._validate(response.json(), texts)
            except (httpx.TimeoutException, httpx.NetworkError) as error:
                last_error = ProviderError(
                    "PROVIDER_TIMEOUT", "Embedding 上游连接失败", retryable=True
                )
                if attempt + 1 < self.max_attempts:
                    time.sleep(min(30.0, float(2**attempt)))
                    continue
                raise last_error from error
        raise last_error or ProviderError("PROVIDER_ERROR", "Embedding 调用失败")

    def _validate(self, payload: dict, texts: Sequence[str]) -> list[list[float]]:
        self.last_usage = payload.get("usage") or {}
        data = payload.get("data") or []
        if len(data) != len(texts):
            raise ProviderError("PROVIDER_INVALID_COUNT", "Embedding 返回数量不一致")
        ordered = sorted(data, key=lambda item: item.get("index", -1))
        vectors = []
        for expected, item in enumerate(ordered):
            if item.get("index") != expected:
                raise ProviderError("PROVIDER_INVALID_ORDER", "Embedding 返回顺序不一致")
            vector = item.get("embedding") or []
            if len(vector) != self.dimensions:
                raise ProviderError("PROVIDER_INVALID_DIMENSIONS", "Embedding 维度不是 1024")
            vectors.append([float(value) for value in vector])
        return vectors

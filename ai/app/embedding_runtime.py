from dataclasses import replace

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import Settings
from app.models import EmbeddingSpace
from app.providers.base import ProviderError
from app.providers.openai_embedding import OpenAICompatibleEmbeddingProvider


def active_embedding_space(session: Session) -> EmbeddingSpace:
    space = session.scalar(select(EmbeddingSpace).where(EmbeddingSpace.status == "active").limit(2))
    if not space:
        raise ProviderError("EMBEDDING_SPACE_NOT_ACTIVE", "没有可用的 Embedding 向量空间")
    return space


def embedding_provider_for_space(
    settings: Settings, space: EmbeddingSpace
) -> OpenAICompatibleEmbeddingProvider:
    return OpenAICompatibleEmbeddingProvider(
        replace(
            settings,
            embedding_model=space.model,
            embedding_dimensions=space.dimensions,
            similarity_threshold=space.similarity_threshold,
        )
    )

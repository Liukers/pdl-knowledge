import hashlib
import hmac

from fastapi import Depends
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.main import app
from app.models import Conversation, Message, MessageFeedback
from app.security import require_service_token


def user_hash(settings, user_id: int) -> str:
    return hmac.new(
        settings.service_token.encode(), str(user_id).encode(), hashlib.sha256
    ).hexdigest()[:16]


@app.get(
    "/internal/observability/messages",
    dependencies=[Depends(require_service_token)],
)
def message_metrics(
    request_id: str = "",
    model: str = "",
    outcome: str = "",
    user_id: int | None = None,
    page: int = 1,
    page_size: int = 50,
):
    settings = get_settings()
    page = max(1, page)
    page_size = min(100, max(1, page_size))
    with Session(create_engine(settings.pg_dsn)) as session:
        query = (
            select(Message, Conversation.user_id)
            .join(Conversation, Message.conversation_id == Conversation.id)
            .where(Message.role == "assistant")
        )
        if request_id:
            query = query.where(Message.request_id == request_id)
        if model:
            query = query.where(Message.model == model)
        if outcome:
            query = query.where(Message.outcome == outcome)
        if user_id is not None:
            query = query.where(Conversation.user_id == user_id)
        rows = session.execute(
            query.order_by(Message.created_at.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        ).all()
        message_ids = [message.id for message, _ in rows]
        feedback = {}
        if message_ids:
            feedback = {
                item.message_id: item.value
                for item in session.scalars(
                    select(MessageFeedback).where(MessageFeedback.message_id.in_(message_ids))
                )
            }
        return {
            "items": [
                {
                    "message_id": str(message.id),
                    "request_id": message.request_id,
                    "user_hash": user_hash(settings, owner_id),
                    "model": message.model,
                    "candidate_count": message.candidate_count,
                    "context_chunk_count": message.context_chunk_count,
                    "outcome": message.outcome,
                    "prompt_tokens": message.prompt_tokens,
                    "completion_tokens": message.completion_tokens,
                    "first_token_latency_ms": message.first_token_latency_ms,
                    "latency_ms": message.latency_ms,
                    "feedback": feedback.get(message.id),
                    "created_at": message.created_at.isoformat(),
                }
                for message, owner_id in rows
            ],
            "page": page,
            "page_size": page_size,
        }

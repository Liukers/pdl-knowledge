import secrets

from fastapi import Header

from app.config import get_settings
from app.errors import APIError


def require_service_token(x_service_token: str | None = Header(default=None)) -> None:
    expected = get_settings().service_token.encode("utf-8")
    provided = (x_service_token or "").encode("utf-8")
    if not secrets.compare_digest(provided, expected):
        raise APIError(401, "UNAUTHORIZED", "服务令牌无效")

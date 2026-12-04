"""鉴权依赖：接口统一通过 get_current_user 保护。"""

from fastapi import Header

from app.core.errors import UNAUTHORIZED, AppError
from app.core.security import decode_access_token


def get_current_user(authorization: str | None = Header(default=None)) -> str:
    if not authorization or not authorization.lower().startswith("bearer "):
        raise AppError(UNAUTHORIZED)
    token = authorization.split(" ", 1)[1].strip()
    return decode_access_token(token)

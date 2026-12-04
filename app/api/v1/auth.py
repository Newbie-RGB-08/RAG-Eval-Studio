"""登录接口。"""

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.deps import get_current_user
from app.core.errors import UNAUTHORIZED, AppError
from app.core.security import create_access_token, verify_password
from app.models import User
from app.schemas import LoginIn, LoginOut

router = APIRouter(prefix="/auth", tags=["auth"])


@router.get("/me")
def me(username: str = Depends(get_current_user)):
    return {"username": username}


@router.post("/login", response_model=LoginOut)
def login(payload: LoginIn, db: Session = Depends(get_db)):
    user = db.execute(select(User).where(User.username == payload.username)).scalar_one_or_none()
    if user is None or not verify_password(payload.password, user.password_hash):
        raise AppError(UNAUTHORIZED, "用户名或密码错误")
    return LoginOut(access_token=create_access_token(user.username))

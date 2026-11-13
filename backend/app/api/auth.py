"""F-01 ログイン: API-01〜API-03（07-api-ipo.md）。"""

import uuid
from datetime import UTC, datetime, timedelta

from fastapi import APIRouter, Request, Response
from pydantic import BaseModel, Field
from sqlalchemy import delete, func, select

from app.api.deps import SESSION_COOKIE, AuthUser, Db
from app.api.errors import ApiError
from app.db.models import Session, User
from app.security import DUMMY_HASH, hash_token, new_session_token, verify_password

router = APIRouter(prefix="/api/v1/sessions")

SESSION_HOURS = 8  # R-01-5（要件の値なので設定にせずコードの定数にする。08 §4）


class LoginRequest(BaseModel):
    login_name: str = Field(min_length=1, max_length=50)
    password: str = Field(min_length=1, max_length=200)


class UserOut(BaseModel):
    id: uuid.UUID
    display_name: str


class SessionOut(BaseModel):
    user: UserOut
    expires_at: datetime


@router.post("", response_model=SessionOut)
def login(body: LoginRequest, response: Response, db: Db) -> SessionOut:
    """API-01。Origin の確認はミドルウェア、入力の検証は LoginRequest。"""
    db.execute(delete(Session).where(Session.expires_at <= func.now()))

    user = db.execute(select(User).where(User.login_name == body.login_name)).scalar_one_or_none()
    if user is None:
        verify_password(DUMMY_HASH, body.password)
        raise ApiError("E-LOGIN-FAILED", "ユーザー名またはパスワードが違います")
    if not verify_password(user.password_hash, body.password):
        raise ApiError("E-LOGIN-FAILED", "ユーザー名またはパスワードが違います")

    token = new_session_token()
    now = datetime.now(UTC)
    expires_at = now + timedelta(hours=SESSION_HOURS)
    db.add(
        Session(
            id=uuid.uuid4(),
            user_id=user.id,
            token_hash=hash_token(token),
            expires_at=expires_at,
            created_at=now,
        )
    )
    response.set_cookie(
        SESSION_COOKIE,
        token,
        max_age=SESSION_HOURS * 3600,
        path="/",
        httponly=True,
        samesite="lax",
    )
    return SessionOut(
        user=UserOut(id=user.id, display_name=user.display_name), expires_at=expires_at
    )


@router.delete("/current", status_code=204)
def logout(request: Request, response: Response, db: Db) -> Response:
    """API-02。セッションが既に無くても 204。"""
    token = request.cookies.get(SESSION_COOKIE)
    if token:
        db.execute(delete(Session).where(Session.token_hash == hash_token(token)))
    response = Response(status_code=204)
    response.delete_cookie(SESSION_COOKIE, path="/", httponly=True, samesite="lax")
    return response


@router.get("/current", response_model=SessionOut)
def current(user: AuthUser) -> SessionOut:
    """API-03。"""
    return SessionOut(
        user=UserOut(id=user.id, display_name=user.display_name), expires_at=user.expires_at
    )

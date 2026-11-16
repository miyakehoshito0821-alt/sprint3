"""操作が共通に使う依存（DB のセッション、認証）。"""

from collections.abc import Iterator
from dataclasses import dataclass
from datetime import datetime
from typing import Annotated
from uuid import UUID

from fastapi import Depends, Request
from sqlalchemy import Engine, func, select
from sqlalchemy.orm import Session as DbSession

from app.api.errors import ApiError
from app.db.models import Session, User
from app.security import hash_token

SESSION_COOKIE = "session"


def get_db(request: Request) -> Iterator[DbSession]:
    """1 回の操作で 1 トランザクション。失敗したら途中の変更を残さない。"""
    engine: Engine = request.app.state.engine
    with DbSession(engine) as db, db.begin():
        yield db


# scope="function": コミットを応答の前に済ませる。既定の "request" では応答のあとに
# コミットされ、すぐ次のリクエストから見えない・コミットの失敗が利用者に届かない
# （https://fastapi.tiangolo.com/tutorial/dependencies/dependencies-with-yield/）
Db = Annotated[DbSession, Depends(get_db, scope="function")]


@dataclass(frozen=True)
class CurrentUser:
    id: UUID
    display_name: str
    session_id: UUID
    expires_at: datetime


def current_user(request: Request, db: Db) -> CurrentUser:
    """API-03 Process 1。無い・expires_at を過ぎた → E-UNAUTHORIZED（R-01-5, R-01-6）。"""
    token = request.cookies.get(SESSION_COOKIE)
    if not token:
        raise ApiError("E-UNAUTHORIZED")
    row = db.execute(
        select(Session, User)
        .join(User, User.id == Session.user_id)
        .where(Session.token_hash == hash_token(token), Session.expires_at > func.now())
    ).first()
    if row is None:
        raise ApiError("E-UNAUTHORIZED")
    session, user = row
    return CurrentUser(
        id=user.id,
        display_name=user.display_name,
        session_id=session.id,
        expires_at=session.expires_at,
    )


AuthUser = Annotated[CurrentUser, Depends(current_user)]

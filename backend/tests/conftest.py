"""結合テストと評価・スタブが共通に使う準備（09-verification.md 冒頭）。

Docker Compose の db にテスト専用のデータベース test_salt_pipe を作り直し、
マイグレーションと初期データを当てる。
各テストのあとに業務データを消し、初期状態（初期データだけ）に戻す。
"""

import os
from collections.abc import Iterator
from pathlib import Path
from typing import TYPE_CHECKING

import pytest
from sqlalchemy import Engine, create_engine, text
from sqlalchemy.engine import URL, make_url

from app.db.migrate import upgrade_to_head

if TYPE_CHECKING:
    from fastapi.testclient import TestClient

TEST_DATABASE = "test_salt_pipe"


@pytest.fixture(scope="session")
def database_url() -> URL:
    base = make_url(os.environ["DATABASE_URL"])
    admin = create_engine(base, isolation_level="AUTOCOMMIT")
    with admin.connect() as connection:
        connection.execute(text(f"DROP DATABASE IF EXISTS {TEST_DATABASE} WITH (FORCE)"))
        connection.execute(text(f"CREATE DATABASE {TEST_DATABASE}"))
    admin.dispose()
    url = base.set(database=TEST_DATABASE)
    upgrade_to_head(url.render_as_string(hide_password=False))
    return url


@pytest.fixture(scope="session")
def engine(database_url: URL) -> Iterator[Engine]:
    created = create_engine(database_url)
    yield created
    created.dispose()


@pytest.fixture
def clean_business_data(engine: Engine) -> Iterator[None]:
    """テストのあとに業務データを消す。結合・評価の conftest が autouse で有効にする。"""
    yield
    with engine.begin() as connection:
        connection.execute(text("TRUNCATE sessions, cases CASCADE"))


APP_ORIGIN = "http://localhost:3000"


@pytest.fixture
def client(engine: Engine, tmp_path: Path) -> Iterator[TestClient]:
    """ブラウザと同じく Origin を付けて呼ぶ。Cookie はクライアントが持つ。"""
    from fastapi.testclient import TestClient

    from app.main import create_app

    env = {
        **os.environ,
        "APP_ORIGIN": APP_ORIGIN,
        "DOCUMENT_STORAGE_DIR": str(tmp_path / "documents"),
        "TRACE_DIR": str(tmp_path / "traces"),
    }
    app = create_app(env=env, engine=engine)
    with TestClient(app, base_url=APP_ORIGIN, headers={"Origin": APP_ORIGIN}) as test_client:
        yield test_client


def seed_user(n: int) -> tuple[str, str]:
    return os.environ[f"SEED_USER_{n}_LOGIN"], os.environ[f"SEED_USER_{n}_PASSWORD"]


def login(client: TestClient, n: int = 1) -> dict[str, object]:
    login_name, password = seed_user(n)
    response = client.post(
        "/api/v1/sessions", json={"login_name": login_name, "password": password}
    )
    assert response.status_code == 200, response.text
    body: dict[str, object] = response.json()
    return body

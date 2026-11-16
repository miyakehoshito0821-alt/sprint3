"""1 回の操作の書き込みは、応答を返す前にコミットする（app/api/deps.py の get_db）。

FastAPI の yield の依存関係は、既定（scope="request"）では応答を返したあとに後片付けが走る
（https://fastapi.tiangolo.com/tutorial/dependencies/dependencies-with-yield/）。
それではコミット前に応答が届き、すぐ次のリクエストからは書いたはずの行が見えない。
"""

import os
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, text

from tests.conftest import APP_ORIGIN
from tests.integration.conftest import seed_user


@pytest.fixture
def watched(engine: Engine, tmp_path: Path) -> Iterator[tuple[TestClient, list[int]]]:
    """応答の始まり（http.response.start）の時点で、別の接続から案件の数を数える。"""
    from app.main import create_app

    env = {
        **os.environ,
        "APP_ORIGIN": APP_ORIGIN,
        "DOCUMENT_STORAGE_DIR": str(tmp_path / "documents"),
        "TRACE_DIR": str(tmp_path / "traces"),
    }
    app = create_app(env=env, engine=engine)
    seen: list[int] = []

    async def asgi(scope: dict[str, Any], receive: Any, send: Any) -> None:
        async def watching_send(message: dict[str, Any]) -> None:
            if (
                message["type"] == "http.response.start"
                and scope.get("method") == "POST"
                and scope.get("path") == "/api/v1/cases"
            ):
                with engine.connect() as connection:
                    seen.append(connection.execute(text("SELECT count(*) FROM cases")).scalar_one())
            await send(message)

        await app(scope, receive, watching_send)

    with TestClient(asgi, base_url=APP_ORIGIN, headers={"Origin": APP_ORIGIN}) as client:
        yield client, seen


def test_a_created_case_is_committed_before_the_response_starts(
    watched: tuple[TestClient, list[int]],
) -> None:
    client, seen = watched
    login_name, password = seed_user(1)
    client.post("/api/v1/sessions", json={"login_name": login_name, "password": password})

    response = client.post(
        "/api/v1/cases", json={"name": "コミットの順の案件", "received_date": "2026-11-16"}
    )

    assert response.status_code == 201, response.text
    assert seen == [1]  # 応答を返し始めた時点で、別の接続から見えている

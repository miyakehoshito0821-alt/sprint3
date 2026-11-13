"""F-01 ログイン（API-01〜API-03）。

TC-001〜TC-004, TC-094, TC-103 と、共通の守り（TC-086〜TC-088 の一部）。

ここで当てる操作は API-01〜API-03。ほかの操作は Task 32 の総ざらいで当てる。
"""

import os

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, text

from tests.integration.conftest import login, seed_user

UNAUTHORIZED_MESSAGE = "ログインの有効期間（8 時間）が切れました。もう一度ログインしてください"


def error_of(response_json: dict[str, object]) -> dict[str, object]:
    error = response_json["error"]
    assert isinstance(error, dict)
    return error


@pytest.mark.parametrize("n", [1, 2, 3])
def test_tc001_each_seed_user_can_log_in_and_is_recognised(client: TestClient, n: int) -> None:
    body = login(client, n)
    user = body["user"]
    assert isinstance(user, dict)
    assert user["display_name"] == os.environ[f"SEED_USER_{n}_NAME"]
    assert "expires_at" in body

    current = client.get("/api/v1/sessions/current")
    assert current.status_code == 200
    assert current.json()["user"] == user


def test_tc001_session_cookie_is_httponly_lax_and_path_root(client: TestClient) -> None:
    login_name, password = seed_user(1)
    response = client.post(
        "/api/v1/sessions", json={"login_name": login_name, "password": password}
    )
    cookie = response.headers["set-cookie"].lower()
    assert cookie.startswith("session=")
    assert "httponly" in cookie
    assert "samesite=lax" in cookie
    assert "path=/" in cookie


def test_tc002_wrong_password_is_rejected_without_saying_which_was_wrong(
    client: TestClient,
) -> None:
    login_name, _ = seed_user(1)
    wrong_password = client.post(
        "/api/v1/sessions", json={"login_name": login_name, "password": "wrong-password"}
    )
    unknown_user = client.post(
        "/api/v1/sessions", json={"login_name": "nobody", "password": "wrong-password"}
    )
    for response in (wrong_password, unknown_user):
        assert response.status_code == 401
        error = error_of(response.json())
        assert error["code"] == "E-LOGIN-FAILED"
        assert error["message"] == "ユーザー名またはパスワードが違います"
        assert error["details"] == []
    assert "session" not in client.cookies


@pytest.mark.parametrize(
    "payload",
    [
        {"login_name": "", "password": "x"},
        {"login_name": "x", "password": ""},
        {"login_name": "x" * 51, "password": "x"},
        {"login_name": "x", "password": "x" * 201},
        {"login_name": "x"},
    ],
)
def test_empty_or_too_long_login_input_is_e_validation(
    client: TestClient, payload: dict[str, str]
) -> None:
    response = client.post("/api/v1/sessions", json=payload)
    assert response.status_code == 400
    error = error_of(response.json())
    assert error["code"] == "E-VALIDATION"
    assert error["message"] == "ユーザー名とパスワードを入力してください"


def test_tc003_operations_after_eight_hours_are_rejected(
    client: TestClient, engine: Engine
) -> None:
    login(client)
    with engine.begin() as connection:
        connection.execute(text("UPDATE sessions SET expires_at = now() - interval '1 second'"))
    response = client.get("/api/v1/sessions/current")
    assert response.status_code == 401
    error = error_of(response.json())
    assert error["code"] == "E-UNAUTHORIZED"
    assert error["message"] == UNAUTHORIZED_MESSAGE


def test_tc003_session_expires_eight_hours_after_login(client: TestClient, engine: Engine) -> None:
    login(client)
    with engine.connect() as connection:
        hours = connection.execute(
            text("SELECT extract(epoch FROM expires_at - created_at) / 3600 FROM sessions")
        ).scalar_one()
    assert round(float(hours), 3) == 8


def test_login_removes_expired_sessions(client: TestClient, engine: Engine) -> None:
    login(client)
    with engine.begin() as connection:
        connection.execute(text("UPDATE sessions SET expires_at = now() - interval '1 second'"))
    login(client)
    with engine.connect() as connection:
        expired = connection.execute(
            text("SELECT count(*) FROM sessions WHERE expires_at < now()")
        ).scalar_one()
    assert expired == 0


@pytest.mark.parametrize("cookie", [None, "not-a-real-token"])
def test_tc004_tc086_without_a_valid_session_api03_is_unauthorized(
    client: TestClient, cookie: str | None
) -> None:
    if cookie:
        client.cookies.set("session", cookie)
    response = client.get("/api/v1/sessions/current")
    assert response.status_code == 401
    assert error_of(response.json())["code"] == "E-UNAUTHORIZED"


def test_tc094_logout_deletes_the_session_and_later_calls_are_unauthorized(
    client: TestClient, engine: Engine
) -> None:
    login(client)
    response = client.delete("/api/v1/sessions/current")
    assert response.status_code == 204
    with engine.connect() as connection:
        assert connection.execute(text("SELECT count(*) FROM sessions")).scalar_one() == 0
    assert client.get("/api/v1/sessions/current").status_code == 401


def test_tc094_logout_without_a_session_is_still_204(client: TestClient) -> None:
    assert client.delete("/api/v1/sessions/current").status_code == 204


@pytest.mark.parametrize(
    ("method", "path", "body"),
    [
        ("POST", "/api/v1/sessions", {"login_name": "a", "password": "b"}),
        ("DELETE", "/api/v1/sessions/current", None),
    ],
)
def test_tc087_tc103_writes_from_another_origin_are_forbidden(
    client: TestClient, engine: Engine, method: str, path: str, body: dict[str, str] | None
) -> None:
    login(client)
    response = client.request(method, path, json=body, headers={"Origin": "http://evil.example"})
    assert response.status_code == 403
    error = error_of(response.json())
    assert error["code"] == "E-FORBIDDEN"
    assert error["message"] == "操作を受け付けられませんでした。画面を読み込み直してください"
    with engine.connect() as connection:
        assert connection.execute(text("SELECT count(*) FROM sessions")).scalar_one() == 1


def test_referer_is_used_when_origin_is_missing(client: TestClient) -> None:
    login_name, password = seed_user(1)
    payload = {"login_name": login_name, "password": password}
    same = client.post(
        "/api/v1/sessions",
        json=payload,
        headers={"Origin": "", "Referer": "http://localhost:3000/login"},
    )
    other = client.post(
        "/api/v1/sessions",
        json=payload,
        headers={"Origin": "", "Referer": "http://evil.example/login"},
    )
    assert same.status_code == 200
    assert other.status_code == 403


def test_write_without_origin_or_referer_is_forbidden(client: TestClient) -> None:
    response = client.post(
        "/api/v1/sessions", json={"login_name": "a", "password": "b"}, headers={"Origin": ""}
    )
    assert response.status_code == 403


def test_tc088_non_json_body_is_e_validation(client: TestClient) -> None:
    response = client.post(
        "/api/v1/sessions", content="login_name=a", headers={"Content-Type": "text/plain"}
    )
    assert response.status_code == 400
    assert error_of(response.json())["code"] == "E-VALIDATION"


def test_unknown_path_returns_the_common_error_shape(client: TestClient) -> None:
    response = client.get("/api/v1/nothing-here")
    assert response.status_code == 404
    assert error_of(response.json())["code"] == "E-NOT-FOUND"


def test_unexpected_failure_in_login_is_e_internal_with_the_login_message(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    import app.api.auth as auth

    def broken(stored_hash: str, password: str) -> bool:
        raise RuntimeError("boom")

    monkeypatch.setattr(auth, "verify_password", broken)
    login_name, password = seed_user(1)
    response = client.post(
        "/api/v1/sessions", json={"login_name": login_name, "password": password}
    )
    assert response.status_code == 500
    error = error_of(response.json())
    assert error["code"] == "E-INTERNAL"
    assert error["message"] == "ログインできませんでした。もう一度お試しください"
    assert error["details"] == []

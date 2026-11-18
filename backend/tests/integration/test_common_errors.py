"""共通エラーの到達（07-api-ipo.md エラーコード一覧と各操作のエラーの表）。TC-086〜TC-093。

全 24 操作を表にし、1 つのテストの中で回して、期待と違った操作をまとめて報告する。
既定の client は本物のエージェントで組み立てているので、
API-11 は実行が始まる前に止まる条件だけで呼ぶ。
"""

import os
import uuid
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, text
from sqlalchemy.exc import OperationalError

from app.api.deps import get_db
from app.main import create_app
from tests.conftest import APP_ORIGIN
from tests.helpers.files import xlsx_bytes
from tests.helpers.review import items_of
from tests.integration.conftest import login, seed_user

Op = tuple[str, str, str, str | None]  # (API, メソッド, パス, 本文の種類)

OPS: list[Op] = [
    ("API-02", "DELETE", "/api/v1/sessions/current", None),
    ("API-03", "GET", "/api/v1/sessions/current", None),
    ("API-04", "GET", "/api/v1/cases", None),
    ("API-05", "POST", "/api/v1/cases", "json"),
    ("API-06", "GET", "/api/v1/cases/{case}", None),
    ("API-07", "DELETE", "/api/v1/cases/{case}", None),
    ("API-08", "PATCH", "/api/v1/cases/{case}", "json"),
    ("API-09", "POST", "/api/v1/cases/{case}/documents", "multipart"),
    ("API-10", "DELETE", "/api/v1/cases/{case}/documents/{doc}?version={version}", None),
    ("API-11", "POST", "/api/v1/cases/{case}/runs", "json"),
    ("API-12", "GET", "/api/v1/cases/{case}/execution-status", None),
    ("API-13", "POST", "/api/v1/cases/{case}/runs/current/cancel", None),
    ("API-14", "GET", "/api/v1/cases/{case}/items", None),
    ("API-15", "GET", "/api/v1/cases/{case}/items/{item}/fields/qty/detail", None),
    ("API-16", "GET", "/api/v1/documents/{pdf}/pages/{page}.png", None),
    ("API-17", "PATCH", "/api/v1/cases/{case}/items/{item}/fields/qty", "json"),
    ("API-18", "POST", "/api/v1/cases/{case}/items/{mail_item}/fields/deliv/confirmations", "json"),
    ("API-19", "POST", "/api/v1/cases/{case}/items", "json"),
    ("API-20", "DELETE", "/api/v1/cases/{case}/items/{item}?version={version}", None),
    ("API-21", "POST", "/api/v1/cases/{case}/confirm", "json"),
    ("API-22", "POST", "/api/v1/cases/{case}/unconfirm", "json"),
    ("API-23", "GET", "/api/v1/cases/{case}/versions/latest/excel", None),
    ("API-24", "GET", "/api/v1/stats/monthly", None),
]
LOGIN: Op = ("API-01", "POST", "/api/v1/sessions", "json")
VERSIONED = {"API-08", "API-09", "API-10", "API-11", "API-17", "API-18", "API-19", "API-20"}
VERSIONED |= {"API-21", "API-22"}  # TC-090 の 10 操作


def json_body(api: str, version: int) -> dict[str, Any]:
    login_name, password = seed_user(1)
    return {
        "API-01": {"login_name": login_name, "password": password},
        "API-05": {"name": f"新しい案件 {uuid.uuid4().hex[:6]}", "received_date": "2026-11-16"},
        "API-08": {
            "version": version,
            "name": "変えた名前",
            "received_date": "2026-11-16",
            "customer_names": [],
        },
        "API-11": {"version": version, "discard_edits": True},
        "API-17": {"version": version, "value": "130"},
        "API-18": {"version": version, "comment": "確認済み"},
        "API-19": {"version": version},
        "API-21": {"version": version},
        "API-22": {"version": version, "reason": "訂正"},
    }[api]


def call(
    client: TestClient,
    op: Op,
    ids: dict[str, Any],
    headers: dict[str, str] | None = None,
    body: str = "valid",
) -> Any:
    """op を ids で埋めて呼ぶ。body が "text" なら text/plain で送る。"""
    api, method, path, kind = op
    url = path.format(**ids)
    if kind is None:
        return client.request(method, url, headers=headers)
    if body == "text":
        return client.request(
            method, url, content="x", headers={**(headers or {}), "Content-Type": "text/plain"}
        )
    if kind == "multipart":
        return client.request(
            method,
            url,
            data={"version": str(ids["version"])},
            files=[("files", ("追加.xlsx", xlsx_bytes()))],
            headers=headers,
        )
    return client.request(method, url, json=json_body(api, ids["version"]), headers=headers)


@pytest.fixture
def ids(client: TestClient, reviewed: dict[str, Any]) -> dict[str, Any]:
    body = items_of(client, reviewed["case_id"])
    return {
        "case": reviewed["case_id"],
        "doc": reviewed["book"],
        "pdf": reviewed["spec"],
        "page": 1,
        "item": body["lines"][0]["item_id"],
        "mail_item": body["lines"][2]["item_id"],
        "version": body["case"]["version"],
    }


def snapshot(engine: Engine) -> tuple[Any, ...]:
    """書き込みが起きていないことを確かめるための、行の数と案件の版。"""
    with engine.connect() as connection:
        return tuple(
            connection.execute(
                text(
                    "SELECT (SELECT count(*) FROM cases), (SELECT coalesce(sum(version), 0)"
                    " FROM cases), (SELECT count(*) FROM documents),"
                    " (SELECT count(*) FROM item_lines), (SELECT count(*) FROM field_histories),"
                    " (SELECT count(*) FROM case_histories), (SELECT count(*) FROM case_versions),"
                    " (SELECT count(*) FROM runs), (SELECT count(*) FROM sessions)"
                )
            ).one()
        )


def mismatches(
    responses: dict[str, Any], status: int, code: str, check: Callable[[Any], bool] | None = None
) -> list[str]:
    wrong = []
    for api, response in responses.items():
        body = response.json() if response.headers.get("content-type") == "application/json" else {}
        got = body.get("error", {}).get("code")
        if response.status_code != status or got != code or (check and not check(response)):
            wrong.append(f"{api}: {response.status_code} {got}")
    return wrong


# ---------------------------------------------------------------- TC-086 E-UNAUTHORIZED


def test_tc086_every_operation_without_a_valid_session_is_unauthorized(
    client: TestClient, engine: Engine, ids: dict[str, Any]
) -> None:
    client.delete("/api/v1/sessions/current")  # Cookie のセッションが無い
    without = {op[0]: call(client, op, ids) for op in OPS}
    login(client)
    with engine.begin() as connection:  # 期限切れのセッション（R-01-5）
        connection.execute(text("UPDATE sessions SET expires_at = now() - interval '1 minute'"))
    expired = {op[0]: call(client, op, ids) for op in OPS}

    for responses in (without, expired):
        assert responses.pop("API-02").status_code == 204  # ログアウトはセッションが無くても 204
        assert mismatches(responses, 401, "E-UNAUTHORIZED") == []


# ---------------------------------------------------------------- TC-087 E-FORBIDDEN


def test_tc087_every_write_from_another_origin_is_forbidden_and_changes_nothing(
    client: TestClient, engine: Engine, ids: dict[str, Any]
) -> None:
    before = snapshot(engine)
    evil = {"Origin": "http://evil.example"}
    writes = [op for op in [LOGIN, *OPS] if op[1] != "GET"]

    responses = {op[0]: call(client, op, ids, headers=evil) for op in writes}

    assert len(responses) == 15  # API-01 と、GET 以外の 14 操作
    assert mismatches(responses, 403, "E-FORBIDDEN") == []
    assert snapshot(engine) == before


# ---------------------------------------------------------------- TC-088 E-VALIDATION（形式）


def test_tc088_every_operation_with_a_body_rejects_a_body_that_is_not_json(
    client: TestClient, engine: Engine, ids: dict[str, Any]
) -> None:
    before = snapshot(engine)
    with_body = [op for op in [LOGIN, *OPS] if op[3] is not None]

    responses = {op[0]: call(client, op, ids, body="text") for op in with_body}

    assert sorted(responses) == [
        "API-01", "API-05", "API-08", "API-09", "API-11", "API-17", "API-18", "API-19",
        "API-21", "API-22",
    ]  # fmt: skip
    assert mismatches(responses, 400, "E-VALIDATION") == []
    assert snapshot(engine) == before


# ---------------------------------------------------------------- TC-089 E-NOT-FOUND


def test_tc089_every_operation_on_something_that_does_not_exist_is_not_found(
    client: TestClient, engine: Engine, ids: dict[str, Any]
) -> None:
    missing = str(uuid.uuid4())
    responses: dict[str, Any] = {}
    for op in OPS:
        api, _, path, _ = op
        if "{case}" in path:
            responses[f"{api} 案件"] = call(client, op, {**ids, "case": missing})
        if "{item}" in path or "{mail_item}" in path:
            responses[f"{api} 品目行"] = call(
                client, op, {**ids, "item": missing, "mail_item": missing}
            )
        if "{doc}" in path:
            responses[f"{api} 書類"] = call(client, op, {**ids, "doc": missing})
        if "{pdf}" in path:
            responses[f"{api} 書類"] = call(client, op, {**ids, "pdf": missing})
            responses[f"{api} ページ"] = call(client, op, {**ids, "page": 99})
    candidate = client.patch(
        f"/api/v1/cases/{ids['case']}/items/{ids['item']}/fields/qty",
        json={"version": ids["version"], "candidate_id": missing},
    )
    responses["API-17 候補"] = candidate

    assert mismatches(responses, 404, "E-NOT-FOUND") == []
    assert len(responses) == 25


# ---------------------------------------------------------------- TC-090 E-STALE


def test_tc090_every_versioned_operation_with_an_old_version_is_stale(
    client: TestClient, engine: Engine, ids: dict[str, Any]
) -> None:
    edited = client.patch(  # 別のセッションが先に変更した
        f"/api/v1/cases/{ids['case']}/items/{ids['item']}/fields/qty",
        json={"version": ids["version"], "value": "125"},
    )
    assert edited.status_code == 200, edited.text
    before = snapshot(engine)

    responses = {op[0]: call(client, op, ids) for op in OPS if op[0] in VERSIONED}

    assert sorted(responses) == sorted(VERSIONED) and len(responses) == 10
    assert mismatches(responses, 409, "E-STALE") == []
    assert snapshot(engine) == before


# ---------------------------------------------------------------- TC-091 E-INTERNAL


@pytest.fixture
def broken_client(engine: Engine, tmp_path: Path) -> Iterator[TestClient]:
    """データベースへの接続が落ちた状態（get_db が OperationalError を上げる）。"""
    env = {
        **os.environ,
        "APP_ORIGIN": APP_ORIGIN,
        "DOCUMENT_STORAGE_DIR": str(tmp_path / "documents"),
        "TRACE_DIR": str(tmp_path / "traces"),
    }
    app = create_app(env=env, engine=engine)

    def broken_db() -> Iterator[Any]:
        raise OperationalError("SELECT 1", {}, ConnectionError("データベースに届かない"))
        yield  # 依存関係を yield の形にそろえる

    app.dependency_overrides[get_db] = broken_db
    with TestClient(app, base_url=APP_ORIGIN, headers={"Origin": APP_ORIGIN}) as test_client:
        test_client.cookies.set("session", "some-token")
        yield test_client


def test_tc091_every_operation_reports_an_unexpected_failure_in_the_common_shape(
    broken_client: TestClient, engine: Engine, ids: dict[str, Any]
) -> None:
    before = snapshot(engine)

    responses = {op[0]: call(broken_client, op, ids) for op in [LOGIN, *OPS]}

    def common_shape(response: Any) -> bool:
        error = response.json()["error"]
        return (
            set(error) == {"code", "message", "details"}
            and error["details"] == []
            and bool(error["message"])
        )

    assert mismatches(responses, 500, "E-INTERNAL", common_shape) == []
    assert snapshot(engine) == before


# ---------------------------------------------------------------- TC-092 E-STATE 一式


def set_status(engine: Engine, case_id: str, status: str) -> None:
    with engine.begin() as connection:
        connection.execute(
            text("UPDATE cases SET status = :s WHERE id = :c"), {"s": status, "c": case_id}
        )


def state_messages(responses: dict[str, Any]) -> dict[str, str | None]:
    return {
        api: (r.json()["error"]["message"] if r.status_code == 409 else f"{r.status_code}")
        for api, r in responses.items()
    }


def test_tc092_operations_that_the_state_does_not_allow_are_e_state(
    client: TestClient, engine: Engine, ids: dict[str, Any]
) -> None:
    case_id = ids["case"]
    by_api = {op[0]: op for op in OPS}

    set_status(engine, case_id, "実行中")  # 1 行目
    running = {
        api: call(client, by_api[api], ids)
        for api in ("API-07", "API-08", "API-09", "API-10", "API-11")
    }
    set_status(engine, case_id, "確認中")  # 2 行目
    not_running = {"API-13": call(client, by_api["API-13"], ids)}
    results = {}
    for status in ("未実行", "失敗"):  # 3 行目
        set_status(engine, case_id, status)
        results[f"API-14 {status}"] = call(client, by_api["API-14"], ids)
    set_status(engine, case_id, "確定済み")  # 4 行目
    confirmed = {
        api: call(client, by_api[api], ids)
        for api in ("API-17", "API-18", "API-19", "API-20", "API-21")
    }
    empty = client.post(  # 8 行目: 書類が 0 の未実行の案件
        "/api/v1/cases", json={"name": "書類なし", "received_date": "2026-11-16"}
    ).json()["case"]
    no_documents = client.post(
        f"/api/v1/cases/{empty['id']}/runs", json={"version": empty["version"]}
    )

    changes = "確定済みの版は変更できません。確定を解除してください"
    documents = "実行中・確定済みの案件の書類は変更できません"
    assert state_messages(running) == {
        "API-07": "実行中の案件は削除できません",
        "API-08": "実行中・確定済みの案件は案件情報を変更できません",
        "API-09": documents,
        "API-10": documents,
        "API-11": "この案件は実行中です",
    }
    assert state_messages(not_running) == {"API-13": "実行中ではありません"}
    assert set(state_messages(results).values()) == {"この案件にはまだ結果がありません"}
    assert state_messages(confirmed) == {
        "API-17": changes,
        "API-18": changes,
        "API-19": changes,
        "API-20": changes,
        "API-21": "確認中の案件だけ確定できます",
    }
    assert state_messages({"API-11": no_documents}) == {"API-11": "書類を 1 つ以上上げてください"}
    # 5〜7 行目は test_field_edit.py・test_rows.py・test_confirm.py・test_excel.py で確かめている


# ---------------------------------------------------------------- TC-093 E-VALIDATION 一式


def test_tc093_inputs_against_each_operations_rules_are_e_validation(
    client: TestClient, engine: Engine, ids: dict[str, Any]
) -> None:
    case_id, version = ids["case"], ids["version"]
    item = f"/api/v1/cases/{case_id}/items/{ids['item']}/fields"
    unauthenticated = TestClient(client.app, base_url=APP_ORIGIN, headers={"Origin": APP_ORIGIN})

    responses = {
        "1 API-01 ユーザー名が空": unauthenticated.post(
            "/api/v1/sessions", json={"login_name": "", "password": "x"}
        ),
        "2 API-09 files なし": client.post(  # ブラウザと同じく multipart（ファイルの欄は空）
            f"/api/v1/cases/{case_id}/documents", files={"version": (None, str(version))}
        ),
        "3 API-11 確認中で discard_edits=false": client.post(
            f"/api/v1/cases/{case_id}/runs", json={"version": version, "discard_edits": False}
        ),
        "4 API-15 項目が price": client.get(f"{item}/price/detail"),
        "5 API-17 値と候補の両方": client.patch(
            f"{item}/qty",
            json={"version": version, "value": "1", "candidate_id": str(uuid.uuid4())},
        ),
        "5 API-17 どちらも無い": client.patch(f"{item}/qty", json={"version": version}),
    }
    set_status(engine, case_id, "確定済み")
    responses["6 API-22 理由が空白だけ"] = client.post(
        f"/api/v1/cases/{case_id}/unconfirm", json={"version": version, "reason": "   "}
    )

    assert mismatches(responses, 400, "E-VALIDATION") == []
    messages = {k: r.json()["error"]["message"] for k, r in responses.items()}
    assert messages["1 API-01 ユーザー名が空"] == "ユーザー名とパスワードを入力してください"
    assert messages["2 API-09 files なし"] == "書類を選んでください"
    assert messages["6 API-22 理由が空白だけ"] == "理由を入力してください"

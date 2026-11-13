"""F-04 案件一覧（API-04）。TC-016, TC-019, TC-020。

絞り込みと検索（TC-017・TC-018）は画面内で行うので Task 10 で確かめる。
"""

import uuid
from datetime import UTC, datetime, timedelta

from fastapi.testclient import TestClient
from sqlalchemy import Engine, text

from tests.integration.conftest import login


def create(client: TestClient, name: str, received: str) -> dict[str, object]:
    response = client.post("/api/v1/cases", json={"name": name, "received_date": received})
    assert response.status_code == 201, response.text
    case: dict[str, object] = response.json()["case"]
    return case


def confirm_at(engine: Engine, case_id: object, created: datetime, confirmed: datetime) -> None:
    with engine.begin() as connection:
        user_id = connection.execute(text("SELECT id FROM users LIMIT 1")).scalar_one()
        connection.execute(
            text(
                "UPDATE cases SET status = '確定済み', created_at = :cr, first_confirmed_at = :cf "
                "WHERE id = :c"
            ),
            {"cr": created, "cf": confirmed, "c": case_id},
        )
        for version_no in (1, 2):
            connection.execute(
                text(
                    "INSERT INTO case_versions (id, case_id, version_no, snapshot_data, line_count,"
                    " confirmed_by) VALUES (:i, :c, :v, '[]', 1, :u)"
                ),
                {"i": uuid.uuid4(), "c": case_id, "v": version_no, "u": user_id},
            )


def test_tc016_cases_are_ordered_by_due_date(client: TestClient) -> None:
    login(client)
    create(client, "期限 3 番目", "2026-11-20")
    create(client, "期限 1 番目", "2026-11-09")
    create(client, "期限 2 番目", "2026-11-13")
    response = client.get("/api/v1/cases")
    assert response.status_code == 200
    names = [c["name"] for c in response.json()["cases"]]
    assert names == ["期限 1 番目", "期限 2 番目", "期限 3 番目"]
    assert response.json()["has_running"] is False


def test_tc019_tc020_badge_and_elapsed_time_of_confirmed_cases(
    client: TestClient, engine: Engine
) -> None:
    login(client)
    # 受領 2026-11-09（月）→ 回答期限 2026-11-12（木）
    early = create(client, "前日に確定", "2026-11-09")
    late = create(client, "翌日に確定", "2026-11-09")
    created = datetime(2026, 11, 9, 1, 0, tzinfo=UTC)
    confirm_at(engine, early["id"], created, datetime(2026, 11, 11, 2, 30, tzinfo=UTC))
    confirm_at(engine, late["id"], created, datetime(2026, 11, 13, 2, 0, tzinfo=UTC))

    cases = {c["name"]: c for c in client.get("/api/v1/cases").json()["cases"]}
    assert cases["前日に確定"]["deadline_badge"] == "期限内"
    assert cases["翌日に確定"]["deadline_badge"] == "期限超過"
    assert cases["前日に確定"]["elapsed_minutes"] == (2 * 24 + 1) * 60 + 30
    assert cases["前日に確定"]["latest_version_no"] == 2
    assert cases["前日に確定"]["status"] == "確定済み"


def test_confirmation_date_uses_japan_time(client: TestClient, engine: Engine) -> None:
    """2026-11-12 23:30 JST は UTC では 14:30。日本時間で期限の当日なので期限内。"""
    login(client)
    case = create(client, "日本時間で当日", "2026-11-09")
    confirm_at(
        engine,
        case["id"],
        datetime(2026, 11, 9, 1, 0, tzinfo=UTC),
        datetime(2026, 11, 12, 14, 30, tzinfo=UTC),
    )
    cases = client.get("/api/v1/cases").json()["cases"]
    assert cases[0]["deadline_badge"] == "期限内"


def test_reviewing_case_without_items_is_flagged_and_running_is_reported(
    client: TestClient, engine: Engine
) -> None:
    login(client)
    empty = create(client, "品目なし", "2026-11-09")
    running = create(client, "実行中", "2026-11-10")
    with engine.begin() as connection:
        user_id = connection.execute(text("SELECT id FROM users LIMIT 1")).scalar_one()
        connection.execute(
            text(
                "INSERT INTO runs (id, case_id, status, phase, trace_path, started_by, finished_at)"
                " VALUES ('run_20261113_000000_aaaa', :c, '品目なし', '完了', 't1', :u, now())"
            ),
            {"c": empty["id"], "u": user_id},
        )
        connection.execute(
            text(
                "UPDATE cases SET status = '確認中', current_run_id = 'run_20261113_000000_aaaa'"
                " WHERE id = :c"
            ),
            {"c": empty["id"]},
        )
        connection.execute(
            text("UPDATE cases SET status = '実行中' WHERE id = :c"), {"c": running["id"]}
        )
    body = client.get("/api/v1/cases").json()
    cases = {c["name"]: c for c in body["cases"]}
    assert cases["品目なし"]["no_items"] is True
    assert cases["実行中"]["no_items"] is False
    assert body["has_running"] is True


def test_unconfirmed_case_past_its_due_date_is_overdue(client: TestClient) -> None:
    login(client)
    past = (datetime.now(UTC) - timedelta(days=30)).date().isoformat()
    create(client, "期限切れ", past)
    assert client.get("/api/v1/cases").json()["cases"][0]["deadline_badge"] == "期限超過"


def test_list_requires_login(client: TestClient) -> None:
    response = client.get("/api/v1/cases")
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "E-UNAUTHORIZED"

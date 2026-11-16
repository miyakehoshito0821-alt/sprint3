"""月次集計（API-24、07-api-ipo.md）。TC-076, TC-077, TC-078。"""

from typing import Any

from fastapi.testclient import TestClient
from sqlalchemy import Engine, text

from tests.integration.conftest import login


def make_case(
    client: TestClient,
    engine: Engine,
    name: str,
    received: str,
    minutes: int | None,
    on_time: bool = True,
) -> str:
    """受領日・作業時間（作成から初回確定まで）・期限内かを決めた案件を作る。"""
    case_id: str = client.post(
        "/api/v1/cases", json={"name": name, "received_date": received}
    ).json()["case"]["id"]
    with engine.begin() as connection:
        connection.execute(
            text(
                "UPDATE cases SET created_at = CAST(:d AS date) + time '01:00',"
                " first_confirmed_at = CASE WHEN CAST(:m AS integer) IS NULL THEN NULL"
                "   ELSE CAST(:d AS date) + time '01:00'"
                "   + make_interval(mins => CAST(:m AS integer)) END,"
                " status = CASE WHEN CAST(:m AS integer) IS NULL THEN '未実行' ELSE '確定済み' END,"
                " due_date = CASE WHEN :ok THEN CAST(:d AS date) + 3 ELSE CAST(:d AS date) - 1 END"
                " WHERE id = :c"
            ),
            {"c": case_id, "d": received, "m": minutes, "ok": on_time},
        )
    return case_id


def stats(client: TestClient) -> list[dict[str, Any]]:
    response = client.get("/api/v1/stats/monthly")
    assert response.status_code == 200, response.text
    months: list[dict[str, Any]] = response.json()["months"]
    return months


def test_tc076_tc077_counts_average_and_on_time_rate_of_a_month(
    client: TestClient, engine: Engine
) -> None:
    login(client)
    make_case(client, engine, "A", "2026-10-05", 60)
    make_case(client, engine, "B", "2026-10-06", 90)
    make_case(client, engine, "C", "2026-10-07", 120, on_time=False)
    make_case(client, engine, "D", "2026-10-08", None)
    deleted = make_case(client, engine, "E", "2026-10-09", 30)
    assert client.delete(f"/api/v1/cases/{deleted}").status_code == 204  # R-16-5

    assert stats(client) == [
        {
            "month": "2026-10",
            "case_count": 4,
            "confirmed_count": 3,
            "avg_minutes": 90,
            "on_time_rate": 67,
            "target_met": False,
        }
    ]


def test_tc078_a_month_at_95_percent_or_more_meets_the_target(
    client: TestClient, engine: Engine
) -> None:
    login(client)
    make_case(client, engine, "11 月", "2026-11-02", 45)
    make_case(client, engine, "9 月", "2026-09-30", 30, on_time=False)

    months = stats(client)

    assert [(m["month"], m["on_time_rate"], m["target_met"]) for m in months] == [
        ("2026-11", 100, True),
        ("2026-09", 0, False),
    ]


def test_api24_without_cases_returns_no_months_and_requires_login(client: TestClient) -> None:
    assert client.get("/api/v1/stats/monthly").status_code == 401
    login(client)

    assert stats(client) == []

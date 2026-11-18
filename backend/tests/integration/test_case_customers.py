"""案件の顧客名（F-02, F-18、R-02-6, R-02-7、API-05, API-06, API-08、T-18）。

TC-161、TC-137 の T-18。
"""

import uuid
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, text

from tests.integration.conftest import login
from tests.integration.test_db_constraints import insert, rejects


def customers(engine: Engine, case_id: str) -> list[tuple[int, str]]:
    with engine.connect() as connection:
        return [
            (row.position, row.name)
            for row in connection.execute(
                text(
                    "SELECT position, name FROM case_customers WHERE case_id = :c ORDER BY position"
                ),
                {"c": case_id},
            )
        ]


def create(client: TestClient, **extra: Any) -> Any:
    return client.post(
        "/api/v1/cases", json={"name": "顧客名の案件", "received_date": "2026-11-18", **extra}
    )


def update(client: TestClient, case_id: str, version: int, names: list[str]) -> Any:
    return client.patch(
        f"/api/v1/cases/{case_id}",
        json={
            "version": version,
            "name": "顧客名の案件",
            "received_date": "2026-11-18",
            "customer_names": names,
        },
    )


def test_tc161_customer_names_are_kept_in_order_and_changes_are_recorded(
    client: TestClient, engine: Engine
) -> None:
    login(client)
    created = create(client, customer_names=[" EPC-P Engineering ", "", "Nihon Plant"])
    assert created.status_code == 201, created.text
    case_id = created.json()["case"]["id"]

    updated = update(client, case_id, 1, ["Nihon Plant", "EPC-P Engineering", "K-Trading"])

    assert updated.status_code == 200, updated.text
    assert customers(engine, case_id) == [
        (1, "Nihon Plant"),
        (2, "EPC-P Engineering"),
        (3, "K-Trading"),
    ]
    detail = client.get(f"/api/v1/cases/{case_id}").json()
    assert detail["customer_names"] == ["Nihon Plant", "EPC-P Engineering", "K-Trading"]
    assert detail["case"]["needs_rerun"] is False
    with engine.connect() as connection:
        rows = connection.execute(
            text(
                "SELECT action_type, before_data, after_data FROM case_histories"
                " WHERE case_id = :c ORDER BY created_at"
            ),
            {"c": case_id},
        ).all()
    assert rows[0].after_data["customer_names"] == ["EPC-P Engineering", "Nihon Plant"]
    assert rows[1].action_type == "case_updated"
    assert rows[1].before_data["customer_names"] == ["EPC-P Engineering", "Nihon Plant"]
    assert rows[1].after_data["customer_names"] == ["Nihon Plant", "EPC-P Engineering", "K-Trading"]


def test_tc161_no_customer_names_is_fine(client: TestClient, engine: Engine) -> None:
    login(client)
    case_id = create(client).json()["case"]["id"]
    assert customers(engine, case_id) == []
    assert client.get(f"/api/v1/cases/{case_id}").json()["customer_names"] == []
    assert update(client, case_id, 1, []).status_code == 200


@pytest.mark.parametrize(
    ("names", "message"),
    [
        (["A", "B", "C", "D", "E", "F"], "顧客名は 5 社までです"),
        (["x" * 101], "顧客名は 1 社 100 文字までです"),
    ],
)
def test_tc161_six_names_or_101_characters_are_rejected_and_nothing_changes(
    client: TestClient, engine: Engine, names: list[str], message: str
) -> None:
    login(client)
    rejected = create(client, customer_names=names)
    assert rejected.status_code == 400
    assert rejected.json()["error"]["message"] == message
    assert rejected.json()["error"]["details"][0]["field"] == "customer_names"

    case_id = create(client, customer_names=["A"]).json()["case"]["id"]
    response = update(client, case_id, 1, names)
    assert response.status_code == 400
    assert response.json()["error"]["message"] == message
    assert customers(engine, case_id) == [(1, "A")]
    assert client.get(f"/api/v1/cases/{case_id}").json()["case"]["version"] == 1


def test_tc161_exactly_five_names_of_100_characters_are_accepted(client: TestClient) -> None:
    login(client)
    names = [c * 100 for c in "ABCDE"]
    assert create(client, customer_names=names).status_code == 201


@pytest.mark.parametrize("status", ["実行中", "確定済み"])
def test_tc161_running_or_confirmed_cases_cannot_change_customer_names(
    client: TestClient, engine: Engine, status: str
) -> None:
    login(client)
    case_id = create(client).json()["case"]["id"]
    with engine.begin() as connection:
        connection.execute(
            text("UPDATE cases SET status = :s WHERE id = :c"), {"s": status, "c": case_id}
        )

    response = update(client, case_id, 1, ["A"])

    assert response.status_code == 409
    assert response.json()["error"]["code"] == "E-STATE"
    assert customers(engine, case_id) == []


def test_tc137_customer_names_go_with_the_case_and_have_limits(
    client: TestClient, engine: Engine
) -> None:
    login(client)
    case_id = create(client, customer_names=["A", "B"]).json()["case"]["id"]

    def row(position: int, name: str) -> dict[str, object]:
        return {"id": uuid.uuid4(), "case_id": case_id, "position": position, "name": name}

    rejects(engine, lambda c: insert(c, "case_customers", row(6, "F")))
    rejects(engine, lambda c: insert(c, "case_customers", row(1, "重複")))
    rejects(engine, lambda c: insert(c, "case_customers", row(3, "")))

    assert client.delete(f"/api/v1/cases/{case_id}").status_code == 204
    assert customers(engine, case_id) == []

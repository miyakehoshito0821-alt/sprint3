"""F-02 案件の登録と変更（API-05, API-08）。TC-006, TC-008〜TC-010, TC-090（API-08 の分）。"""

import pytest
from fastapi.testclient import TestClient
from httpx import Response
from sqlalchemy import Engine, text

from tests.integration.conftest import login


def create(
    client: TestClient, name: str = "EPC-F 社 プラント配管", received: str = "2026-11-13"
) -> Response:
    return client.post("/api/v1/cases", json={"name": name, "received_date": received})


def set_status(engine: Engine, case_id: str, status: str) -> None:
    with engine.begin() as connection:
        connection.execute(
            text("UPDATE cases SET status = :s WHERE id = :c"), {"s": status, "c": case_id}
        )


def test_tc006_registering_creates_an_unrun_case_with_creator_time_and_history(
    client: TestClient, engine: Engine
) -> None:
    me = login(client)
    response = create(client, "  EPC-F 社 プラント配管  ", "2026-11-13")
    assert response.status_code == 201, response.text
    case = response.json()["case"]
    assert case["name"] == "EPC-F 社 プラント配管"
    assert case["status"] == "未実行"
    assert case["received_date"] == "2026-11-13"
    assert case["due_date"] == "2026-11-18"
    assert case["version"] == 1
    assert case["no_items"] is False
    assert case["latest_version_no"] is None
    assert case["deadline_badge"] is None
    assert case["elapsed_minutes"] == 0
    with engine.connect() as connection:
        row = connection.execute(
            text("SELECT created_by::text, created_at FROM cases WHERE id = :c"), {"c": case["id"]}
        ).one()
        history = connection.execute(
            text("SELECT action_type, user_id::text, after_data FROM case_histories")
        ).one()
    user = me["user"]
    assert isinstance(user, dict)
    assert row.created_by == user["id"]
    assert row.created_at is not None
    assert history.action_type == "case_created"
    assert history.user_id == user["id"]
    assert history.after_data == {
        "name": "EPC-F 社 プラント配管",
        "received_date": "2026-11-13",
        "due_date": "2026-11-18",
        "customer_names": [],
    }


@pytest.mark.parametrize(
    ("payload", "rule", "message"),
    [
        ({"name": "", "received_date": "2026-11-13"}, "R-02-1", "案件名を入力してください"),
        ({"name": "   ", "received_date": "2026-11-13"}, "R-02-1", "案件名を入力してください"),
        ({"name": "x" * 101, "received_date": "2026-11-13"}, "R-02-1", "案件名は 100 文字までです"),
        (
            {"name": "a/b", "received_date": "2026-11-13"},
            "R-02-2",
            '案件名に使えない記号が含まれています（\\ / : * ? " < > |）',
        ),
        ({"name": "案件", "received_date": ""}, "R-02-4", "受領日を入力してください"),
        ({"name": "案件"}, "R-02-4", "受領日を入力してください"),
        ({"name": "案件", "received_date": "2026-13-40"}, "R-02-4", "受領日を入力してください"),
    ],
)
def test_tc008_invalid_input_is_not_registered_and_names_the_rule(
    client: TestClient, engine: Engine, payload: dict[str, str], rule: str, message: str
) -> None:
    login(client)
    response = client.post("/api/v1/cases", json=payload)
    assert response.status_code == 400
    error = response.json()["error"]
    assert error["code"] == "E-VALIDATION"
    assert error["message"] == message
    assert {"rule": rule, "message": message}.items() <= error["details"][0].items()
    with engine.connect() as connection:
        assert connection.execute(text("SELECT count(*) FROM cases")).scalar_one() == 0


def test_tc008_name_of_exactly_100_characters_is_accepted(client: TestClient) -> None:
    login(client)
    assert create(client, "x" * 100).status_code == 201


def test_tc008_duplicate_name_is_rejected(client: TestClient) -> None:
    login(client)
    assert create(client, "同じ名前").status_code == 201
    response = create(client, "同じ名前")
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "E-DUPLICATE-NAME"
    assert response.json()["error"]["message"] == "既に存在する案件名です"


def test_tc009_changing_received_date_recomputes_due_date_and_records_history(
    client: TestClient, engine: Engine
) -> None:
    login(client)
    case = create(client, "変更する案件", "2026-11-09").json()["case"]
    set_status(engine, case["id"], "確認中")
    response = client.patch(
        f"/api/v1/cases/{case['id']}",
        json={
            "version": 1,
            "name": "変更した案件",
            "received_date": "2026-11-13",
            "customer_names": [],
        },
    )
    assert response.status_code == 200, response.text
    updated = response.json()["case"]
    assert updated["due_date"] == "2026-11-18"
    assert updated["name"] == "変更した案件"
    assert updated["version"] == 2
    with engine.connect() as connection:
        history = connection.execute(
            text(
                "SELECT before_data, after_data FROM case_histories "
                "WHERE action_type = 'case_updated'"
            )
        ).one()
    assert history.before_data == {
        "name": "変更する案件",
        "received_date": "2026-11-09",
        "due_date": "2026-11-12",
        "customer_names": [],
    }
    assert history.after_data == {
        "name": "変更した案件",
        "received_date": "2026-11-13",
        "due_date": "2026-11-18",
        "customer_names": [],
    }


@pytest.mark.parametrize("status", ["実行中", "確定済み"])
def test_tc010_running_or_confirmed_cases_cannot_be_changed(
    client: TestClient, engine: Engine, status: str
) -> None:
    login(client)
    case = create(client).json()["case"]
    set_status(engine, case["id"], status)
    response = client.patch(
        f"/api/v1/cases/{case['id']}",
        json={"version": 1, "name": "別名", "received_date": "2026-11-13", "customer_names": []},
    )
    assert response.status_code == 409
    error = response.json()["error"]
    assert error["code"] == "E-STATE"
    assert error["message"] == "実行中・確定済みの案件は案件情報を変更できません"


@pytest.mark.parametrize("status", ["未実行", "確認中", "失敗"])
def test_tc010_unrun_reviewing_or_failed_cases_can_be_changed(
    client: TestClient, engine: Engine, status: str
) -> None:
    login(client)
    case = create(client).json()["case"]
    set_status(engine, case["id"], status)
    response = client.patch(
        f"/api/v1/cases/{case['id']}",
        json={"version": 1, "name": "別名", "received_date": "2026-11-13", "customer_names": []},
    )
    assert response.status_code == 200


def test_tc090_stale_version_is_rejected_and_nothing_changes(
    client: TestClient, engine: Engine
) -> None:
    login(client)
    case = create(client, "元の名前").json()["case"]
    first = client.patch(
        f"/api/v1/cases/{case['id']}",
        json={
            "version": 1,
            "name": "先の変更",
            "received_date": "2026-11-13",
            "customer_names": [],
        },
    )
    assert first.status_code == 200
    stale = client.patch(
        f"/api/v1/cases/{case['id']}",
        json={
            "version": 1,
            "name": "後の変更",
            "received_date": "2026-11-13",
            "customer_names": [],
        },
    )
    assert stale.status_code == 409
    assert stale.json()["error"]["code"] == "E-STALE"
    assert (
        stale.json()["error"]["message"] == "他の人が先に変更しました。画面を読み込み直してください"
    )
    with engine.connect() as connection:
        assert connection.execute(text("SELECT name FROM cases")).scalar_one() == "先の変更"


def test_changing_to_another_cases_name_is_duplicate(client: TestClient) -> None:
    login(client)
    create(client, "A")
    b = create(client, "B").json()["case"]
    response = client.patch(
        f"/api/v1/cases/{b['id']}",
        json={"version": 1, "name": "A", "received_date": "2026-11-13", "customer_names": []},
    )
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "E-DUPLICATE-NAME"


def test_keeping_the_same_name_is_not_a_duplicate(client: TestClient) -> None:
    login(client)
    a = create(client, "A").json()["case"]
    response = client.patch(
        f"/api/v1/cases/{a['id']}",
        json={"version": 1, "name": "A", "received_date": "2026-11-16", "customer_names": []},
    )
    assert response.status_code == 200


def test_unknown_case_is_not_found(client: TestClient) -> None:
    login(client)
    response = client.patch(
        "/api/v1/cases/00000000-0000-4000-8000-000000000000",
        json={"version": 1, "name": "A", "received_date": "2026-11-13", "customer_names": []},
    )
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "E-NOT-FOUND"

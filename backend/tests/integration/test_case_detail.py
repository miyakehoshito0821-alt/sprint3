"""API-06 案件の詳細（07-api-ipo.md）。書類・読込状態・実行の履歴・確定の履歴。"""

import uuid

from fastapi.testclient import TestClient
from sqlalchemy import Engine, text

from tests.helpers.files import pdf_bytes, xlsx_bytes
from tests.integration.conftest import login


def setup_case(client: TestClient) -> dict[str, object]:
    case: dict[str, object] = client.post(
        "/api/v1/cases", json={"name": "詳細の案件", "received_date": "2026-11-13"}
    ).json()["case"]
    client.post(
        f"/api/v1/cases/{case['id']}/documents",
        data={"version": "1"},
        files=[("files", ("a.xlsx", xlsx_bytes())), ("files", ("b.pdf", pdf_bytes(2)))],
    )
    return case


def test_api06_returns_case_documents_and_empty_histories(client: TestClient) -> None:
    login(client)
    case = setup_case(client)
    response = client.get(f"/api/v1/cases/{case['id']}")
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["case"]["name"] == "詳細の案件"
    assert body["case"]["needs_rerun"] is False
    assert body["case"]["version"] == 2
    assert [d["file_name"] for d in body["documents"]] == ["a.xlsx", "b.pdf"]
    assert {d["read_status"] for d in body["documents"]} == {"未読込"}
    assert body["current_run"] is None
    assert body["runs"] == []
    assert body["versions"] == []


def test_api06_shows_the_latest_run_its_read_statuses_and_versions(
    client: TestClient, engine: Engine
) -> None:
    login(client)
    case = setup_case(client)
    with engine.begin() as connection:
        user_id, user_name = connection.execute(
            text("SELECT id, display_name FROM users ORDER BY login_name LIMIT 1")
        ).one()
        doc_ids = (
            connection.execute(text("SELECT id FROM documents ORDER BY created_at")).scalars().all()
        )
        connection.execute(
            text(
                "INSERT INTO runs (id, case_id, status, phase, trace_path, started_by, started_at,"
                " finished_at, failure_code, failure_detail) VALUES"
                " ('run_20261113_010000_aaaa', :c, '失敗', '抽出', 't1', :u,"
                "  now() - interval '1 hour', now() - interval '50 minutes',"
                "  'FILE_UNREADABLE', 'b.pdf'),"
                " ('run_20261113_020000_bbbb', :c, '成功', '完了', 't2', :u,"
                "  now() - interval '10 minutes', now(), NULL, NULL)"
            ),
            {"c": case["id"], "u": user_id},
        )
        connection.execute(
            text(
                "INSERT INTO run_documents (run_id, document_id, status) VALUES"
                " ('run_20261113_010000_aaaa', :d1, '読込失敗'),"
                " ('run_20261113_020000_bbbb', :d1, '読込済')"
            ),
            {"d1": doc_ids[0]},
        )
        connection.execute(
            text(
                "INSERT INTO case_versions (id, case_id, version_no, snapshot_data, line_count,"
                " confirmed_by, unconfirmed_by, unconfirmed_at, unconfirm_reason) VALUES"
                " (:i, :c, 1, '[]', 3, :u, :u, now(), '数量の訂正')"
            ),
            {"i": uuid.uuid4(), "c": case["id"], "u": user_id},
        )
    body = client.get(f"/api/v1/cases/{case['id']}").json()
    assert body["current_run"]["id"] == "run_20261113_020000_bbbb"
    assert body["current_run"]["status"] == "成功"
    assert [r["id"] for r in body["runs"]] == [
        "run_20261113_020000_bbbb",
        "run_20261113_010000_aaaa",
    ]
    assert body["runs"][1]["failure_code"] == "FILE_UNREADABLE"
    statuses = {d["file_name"]: d["read_status"] for d in body["documents"]}
    assert statuses == {"a.xlsx": "読込済", "b.pdf": "未読込"}
    assert body["versions"] == [
        {
            "version_no": 1,
            "confirmed_at": body["versions"][0]["confirmed_at"],
            "confirmed_by_name": user_name,
            "unconfirmed_at": body["versions"][0]["unconfirmed_at"],
            "unconfirmed_by_name": user_name,
            "unconfirm_reason": "数量の訂正",
        }
    ]


def test_api06_unknown_case_is_not_found(client: TestClient) -> None:
    login(client)
    response = client.get("/api/v1/cases/00000000-0000-4000-8000-000000000000")
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "E-NOT-FOUND"

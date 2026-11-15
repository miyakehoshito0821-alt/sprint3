"""F-15 案件の削除（API-07）。TC-073〜TC-075, TC-108（N-12）。"""

import uuid
from pathlib import Path

from fastapi.testclient import TestClient
from sqlalchemy import Engine, text

from tests.helpers.files import eml_bytes, pdf_bytes, xlsx_bytes
from tests.integration.conftest import login


def case_with_everything(client: TestClient, engine: Engine, tmp_path: Path, name: str) -> str:
    """書類・実行とトレース・品目・確定の履歴を持つ案件。"""
    response = client.post("/api/v1/cases", json={"name": name, "received_date": "2026-11-13"})
    case_id: str = response.json()["case"]["id"]
    response = client.post(
        f"/api/v1/cases/{case_id}/documents",
        data={"version": "1"},
        files=[
            ("files", ("品目.xlsx", xlsx_bytes())),
            ("files", ("仕様書.pdf", pdf_bytes(1, text="OD 168.3"))),
            ("files", ("引合.eml", eml_bytes())),
        ],
    )
    assert response.status_code == 201, response.text
    run_id = f"run_20261113_120000_{uuid.uuid4().hex[:4]}"
    trace = tmp_path / "traces" / f"{run_id}.jsonl"
    trace.parent.mkdir(parents=True, exist_ok=True)
    trace.write_text('{"kind": "start"}\n', encoding="utf-8")
    with engine.begin() as connection:
        user_id = connection.execute(text("SELECT id FROM users LIMIT 1")).scalar_one()
        document_id = connection.execute(
            text("SELECT id FROM documents WHERE case_id = :c LIMIT 1"), {"c": case_id}
        ).scalar_one()
        connection.execute(
            text(
                "INSERT INTO runs (id, case_id, status, trace_path, started_by, finished_at)"
                " VALUES (:r, :c, '成功', :t, :u, now())"
            ),
            {"r": run_id, "c": case_id, "t": str(trace), "u": user_id},
        )
        connection.execute(
            text("INSERT INTO run_documents (run_id, document_id) VALUES (:r, :d)"),
            {"r": run_id, "d": document_id},
        )
        line_id = uuid.uuid4()
        connection.execute(
            text("INSERT INTO item_lines (id, case_id, run_id, line_no) VALUES (:i, :c, :r, 1)"),
            {"i": line_id, "c": case_id, "r": run_id},
        )
        connection.execute(
            text("INSERT INTO line_fields (id, item_line_id, field_name) VALUES (:i, :l, 'od')"),
            {"i": uuid.uuid4(), "l": line_id},
        )
        connection.execute(
            text(
                "INSERT INTO case_versions"
                " (id, case_id, version_no, snapshot_data, line_count, confirmed_by)"
                " VALUES (:i, :c, 1, '[]', 1, :u)"
            ),
            {"i": uuid.uuid4(), "c": case_id, "u": user_id},
        )
        connection.execute(
            text("UPDATE cases SET status = '確定済み', current_run_id = :r WHERE id = :c"),
            {"r": run_id, "c": case_id},
        )
    return case_id


def stored_files(engine: Engine, case_id: str) -> list[Path]:
    with engine.connect() as connection:
        documents = connection.execute(
            text("SELECT storage_path FROM documents WHERE case_id = :c"), {"c": case_id}
        ).scalars()
        traces = connection.execute(
            text("SELECT trace_path FROM runs WHERE case_id = :c"), {"c": case_id}
        ).scalars()
        return [Path(p) for p in [*documents, *traces]]


def count_rows(engine: Engine, case_id: str) -> dict[str, int]:
    """その案件に属する行の数（T-03 と、案件に属する子の表）。"""
    queries = {
        "cases": "SELECT count(*) FROM cases WHERE id = :c",
        "documents": "SELECT count(*) FROM documents WHERE case_id = :c",
        "runs": "SELECT count(*) FROM runs WHERE case_id = :c",
        "run_documents": (
            "SELECT count(*) FROM run_documents rd JOIN runs r ON r.id = rd.run_id"
            " WHERE r.case_id = :c"
        ),
        "item_lines": "SELECT count(*) FROM item_lines WHERE case_id = :c",
        "line_fields": (
            "SELECT count(*) FROM line_fields f JOIN item_lines l ON l.id = f.item_line_id"
            " WHERE l.case_id = :c"
        ),
        "case_histories": "SELECT count(*) FROM case_histories WHERE case_id = :c",
        "case_versions": "SELECT count(*) FROM case_versions WHERE case_id = :c",
    }
    with engine.connect() as connection:
        return {
            name: connection.execute(text(sql), {"c": case_id}).scalar_one()
            for name, sql in queries.items()
        }


def test_tc073_nothing_is_removed_until_the_delete_is_confirmed(
    client: TestClient, engine: Engine, tmp_path: Path
) -> None:
    """確認ダイアログで了承するまで API-07 は呼ばれない（画面の側は vitest で確かめる）。"""
    login(client)
    case_id = case_with_everything(client, engine, tmp_path, "残る案件")
    files = stored_files(engine, case_id)

    assert client.get(f"/api/v1/cases/{case_id}").status_code == 200
    assert all(count > 0 for count in count_rows(engine, case_id).values())
    assert files and all(path.exists() for path in files)


def test_tc074_tc108_delete_removes_rows_originals_and_traces(
    client: TestClient, engine: Engine, tmp_path: Path
) -> None:
    login(client)
    case_id = case_with_everything(client, engine, tmp_path, "消す案件")
    other_id = case_with_everything(client, engine, tmp_path, "別の案件")
    files = stored_files(engine, case_id)
    other_files = stored_files(engine, other_id)
    assert len(files) == 4  # .xlsx・.pdf・.eml、トレース 1 つ

    response = client.delete(f"/api/v1/cases/{case_id}")

    assert response.status_code == 204, response.text
    assert response.content == b""
    assert all(count == 0 for count in count_rows(engine, case_id).values())
    assert not any(path.exists() for path in files)
    assert not (tmp_path / "documents" / case_id).exists()
    assert all(count > 0 for count in count_rows(engine, other_id).values())
    assert all(path.exists() for path in other_files)


def test_tc074_second_delete_is_not_found(
    client: TestClient, engine: Engine, tmp_path: Path
) -> None:
    login(client)
    case_id = case_with_everything(client, engine, tmp_path, "二度消す案件")
    assert client.delete(f"/api/v1/cases/{case_id}").status_code == 204

    response = client.delete(f"/api/v1/cases/{case_id}")

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "E-NOT-FOUND"


def test_tc074_delete_continues_when_some_files_are_already_gone(
    client: TestClient, engine: Engine, tmp_path: Path
) -> None:
    """ファイルの削除の途中で止まったあとの、もう一度の削除（07 API-07 の 500 の行）。"""
    login(client)
    case_id = case_with_everything(client, engine, tmp_path, "途中まで消えた案件")
    files = stored_files(engine, case_id)
    files[0].unlink()

    response = client.delete(f"/api/v1/cases/{case_id}")

    assert response.status_code == 204, response.text
    assert all(count == 0 for count in count_rows(engine, case_id).values())
    assert not any(path.exists() for path in files)


def test_tc075_running_case_cannot_be_deleted(
    client: TestClient, engine: Engine, tmp_path: Path
) -> None:
    login(client)
    case_id = case_with_everything(client, engine, tmp_path, "実行中の案件")
    with engine.begin() as connection:
        connection.execute(text("UPDATE cases SET status = '実行中' WHERE id = :c"), {"c": case_id})
    files = stored_files(engine, case_id)

    response = client.delete(f"/api/v1/cases/{case_id}")

    assert response.status_code == 409
    assert response.json()["error"] == {
        "code": "E-STATE",
        "message": "実行中の案件は削除できません",
        "details": [],
    }
    assert all(count > 0 for count in count_rows(engine, case_id).values())
    assert all(path.exists() for path in files)


def test_delete_requires_login(client: TestClient) -> None:
    response = client.delete(f"/api/v1/cases/{uuid.uuid4()}")

    assert response.status_code == 401

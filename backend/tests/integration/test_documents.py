"""F-03 書類のアップロードと削除（API-09, API-10）。TC-011〜TC-015, TC-100（ファイルの部分）。"""

from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from httpx import Response
from sqlalchemy import Engine, text

from tests.helpers.files import eml_bytes, padded, pdf_bytes, xlsx_bytes
from tests.integration.conftest import login

MB20 = 20 * 1024 * 1024


def new_case(client: TestClient) -> dict[str, object]:
    response = client.post(
        "/api/v1/cases", json={"name": "書類の案件", "received_date": "2026-11-13"}
    )
    case: dict[str, object] = response.json()["case"]
    return case


def upload(
    client: TestClient, case: dict[str, object], files: list[tuple[str, bytes]], version: int = 1
) -> Response:
    return client.post(
        f"/api/v1/cases/{case['id']}/documents",
        data={"version": str(version)},
        files=[("files", (name, content)) for name, content in files],
    )


def set_status(engine: Engine, case: dict[str, object], status: str) -> None:
    with engine.begin() as connection:
        connection.execute(
            text("UPDATE cases SET status = :s WHERE id = :c"), {"s": status, "c": case["id"]}
        )


def test_tc011_each_supported_kind_is_accepted_and_stored(
    client: TestClient, engine: Engine
) -> None:
    login(client)
    case = new_case(client)
    response = upload(
        client,
        case,
        [
            ("品目.xlsx", xlsx_bytes()),
            ("仕様書.pdf", pdf_bytes(3, text="OD 168.3 WT 7.11")),
            ("スキャン.pdf", pdf_bytes(1)),
            ("引合.eml", eml_bytes()),
        ],
    )
    assert response.status_code == 201, response.text
    body = response.json()
    documents = {d["file_name"]: d for d in body["documents"]}
    assert documents["品目.xlsx"]["kind"] == "xlsx"
    assert documents["仕様書.pdf"]["kind"] == "pdf"
    assert documents["仕様書.pdf"]["page_count"] == 3
    assert documents["仕様書.pdf"]["is_scanned"] is False
    assert documents["スキャン.pdf"]["is_scanned"] is True
    assert documents["品目.xlsx"]["is_scanned"] is False
    assert documents["引合.eml"]["kind"] == "eml"
    assert documents["品目.xlsx"]["page_count"] is None
    assert all(d["read_status"] == "未読込" for d in body["documents"])
    assert body["case"]["version"] == 2
    assert body["case"]["needs_rerun"] is False
    with engine.connect() as connection:
        rows = connection.execute(
            text("SELECT storage_path, sha256, size_bytes, uploaded_by FROM documents")
        ).all()
        histories = (
            connection.execute(
                text("SELECT after_data FROM case_histories WHERE action_type = 'document_added'")
            )
            .scalars()
            .all()
        )
    assert len(rows) == 4
    for row in rows:
        assert Path(row.storage_path).read_bytes()
        assert len(row.sha256) == 64
        assert row.uploaded_by is not None
    assert {"file_name": "品目.xlsx", "kind": "xlsx", "size_bytes": len(xlsx_bytes())} in histories


@pytest.mark.parametrize(
    ("name", "content"),
    [
        ("古い.xls", b"\xd0\xcf\x11\xe0" + b"\0" * 100),
        ("メール.msg", b"\xd0\xcf\x11\xe0" + b"\0" * 100),
        ("文書.docx", xlsx_bytes()),
        ("偽物.pdf", b"not a pdf at all"),
        ("偽物.xlsx", b"plain text"),
    ],
)
def test_tc012_unsupported_files_are_rejected_with_the_file_name(
    client: TestClient, engine: Engine, name: str, content: bytes
) -> None:
    login(client)
    case = new_case(client)
    response = upload(client, case, [("正しい.pdf", pdf_bytes()), (name, content)])
    assert response.status_code == 415
    error = response.json()["error"]
    assert error["code"] == "E-UNSUPPORTED-FILE"
    assert error["message"] == f"対応していない形式です（.xlsx / .pdf / .eml のみ）: {name}"
    with engine.connect() as connection:
        assert connection.execute(text("SELECT count(*) FROM documents")).scalar_one() == 0


def test_tc013_tc100_file_over_20mb_is_rejected_and_exactly_20mb_is_accepted(
    client: TestClient,
) -> None:
    login(client)
    case = new_case(client)
    too_large = upload(client, case, [("大きい.pdf", padded(b"%PDF-1.4\n", MB20 + 1))])
    assert too_large.status_code == 413
    assert (
        too_large.json()["error"]["message"] == "1 ファイルの上限（20MB）を超えています: 大きい.pdf"
    )
    exact = upload(client, case, [("ちょうど.pdf", padded(b"%PDF-1.4\n", MB20))])
    assert exact.status_code == 201
    assert exact.json()["documents"][0]["page_count"] is None


def test_tc013_tc100_the_21st_file_is_rejected_and_20_are_accepted(client: TestClient) -> None:
    login(client)
    case = new_case(client)
    first = upload(client, case, [(f"{i}.pdf", pdf_bytes()) for i in range(19)])
    assert first.status_code == 201
    over = upload(client, case, [("20.pdf", pdf_bytes()), ("21.pdf", pdf_bytes())], version=2)
    assert over.status_code == 409
    assert over.json()["error"]["code"] == "E-TOO-MANY-FILES"
    assert over.json()["error"]["message"] == "1 案件の上限（20 ファイル）を超えています"
    twentieth = upload(client, case, [("20.pdf", pdf_bytes())], version=2)
    assert twentieth.status_code == 201


def test_empty_upload_is_e_validation(client: TestClient) -> None:
    login(client)
    case = new_case(client)
    # ブラウザと同じく multipart で送る（ファイルの欄は空）
    response = client.post(f"/api/v1/cases/{case['id']}/documents", files={"version": (None, "1")})
    assert response.status_code == 400
    assert response.json()["error"]["message"] == "書類を選んでください"


@pytest.mark.parametrize("status", ["確認中", "失敗"])
def test_tc014_changing_documents_of_a_reviewed_case_needs_a_rerun(
    client: TestClient, engine: Engine, status: str
) -> None:
    login(client)
    case = new_case(client)
    set_status(engine, case, status)
    response = upload(client, case, [("追加.pdf", pdf_bytes())])
    assert response.json()["case"]["needs_rerun"] is True


def test_tc014_removing_a_document_also_needs_a_rerun_and_deletes_the_file(
    client: TestClient, engine: Engine
) -> None:
    login(client)
    case = new_case(client)
    added = upload(client, case, [("a.pdf", pdf_bytes())]).json()
    document = added["documents"][0]
    with engine.connect() as connection:
        path = connection.execute(text("SELECT storage_path FROM documents")).scalar_one()
    set_status(engine, case, "確認中")
    response = client.delete(
        f"/api/v1/cases/{case['id']}/documents/{document['id']}", params={"version": 2}
    )
    assert response.status_code == 200, response.text
    assert response.json()["case"]["needs_rerun"] is True
    assert response.json()["case"]["version"] == 3
    assert not Path(path).exists()
    with engine.connect() as connection:
        assert connection.execute(text("SELECT count(*) FROM documents")).scalar_one() == 0
        removed = connection.execute(
            text("SELECT before_data FROM case_histories WHERE action_type = 'document_removed'")
        ).scalar_one()
    assert removed["file_name"] == "a.pdf"


def test_unrun_case_does_not_need_a_rerun(client: TestClient) -> None:
    login(client)
    case = new_case(client)
    assert upload(client, case, [("a.pdf", pdf_bytes())]).json()["case"]["needs_rerun"] is False


@pytest.mark.parametrize("status", ["実行中", "確定済み"])
def test_tc015_running_or_confirmed_cases_cannot_change_documents(
    client: TestClient, engine: Engine, status: str
) -> None:
    login(client)
    case = new_case(client)
    document = upload(client, case, [("a.pdf", pdf_bytes())]).json()["documents"][0]
    set_status(engine, case, status)
    message = "実行中・確定済みの案件の書類は変更できません"
    add = upload(client, case, [("b.pdf", pdf_bytes())], version=2)
    remove = client.delete(
        f"/api/v1/cases/{case['id']}/documents/{document['id']}", params={"version": 2}
    )
    for response in (add, remove):
        assert response.status_code == 409
        assert response.json()["error"] == {"code": "E-STATE", "message": message, "details": []}


def test_stale_version_and_unknown_document(client: TestClient) -> None:
    login(client)
    case = new_case(client)
    assert upload(client, case, [("a.pdf", pdf_bytes())], version=9).status_code == 409
    missing = client.delete(
        f"/api/v1/cases/{case['id']}/documents/00000000-0000-4000-8000-000000000000",
        params={"version": 1},
    )
    assert missing.status_code == 404

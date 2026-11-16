"""確定版 Excel（API-23、07-api-ipo.md）。TC-065〜TC-069, TC-107。"""

import io
import uuid
from typing import Any
from urllib.parse import quote

from fastapi.testclient import TestClient
from openpyxl import load_workbook
from sqlalchemy import Engine, text

from tests.helpers.review import BOOK, MAIL, SPEC, items_of


def resolve_all(engine: Engine, run_id: str) -> None:
    with engine.begin() as connection:
        connection.execute(
            text(
                "UPDATE line_fields SET confirmed_comment = '確認済み', confirmed_at = now(),"
                " confirmed_by = (SELECT id FROM users LIMIT 1)"
                " WHERE judgement <> 'ok' AND confirmed_at IS NULL"
                " AND item_line_id IN (SELECT id FROM item_lines WHERE run_id = :r)"
            ),
            {"r": run_id},
        )


def version_of(client: TestClient, case_id: str) -> int:
    version: int = client.get(f"/api/v1/cases/{case_id}").json()["case"]["version"]
    return version


def confirmed(client: TestClient, engine: Engine, reviewed: dict[str, Any]) -> str:
    resolve_all(engine, reviewed["run"].run_id)
    response = client.post(
        f"/api/v1/cases/{reviewed['case_id']}/confirm",
        json={"version": version_of(client, reviewed["case_id"])},
    )
    assert response.status_code == 200, response.text
    case_id: str = reviewed["case_id"]
    return case_id


def download(client: TestClient, case_id: str) -> Any:
    return client.get(f"/api/v1/cases/{case_id}/versions/latest/excel")


def sheet_rows(content: bytes) -> list[list[Any]]:
    workbook = load_workbook(io.BytesIO(content))
    assert len(workbook.worksheets) == 1
    return [list(row) for row in workbook.worksheets[0].iter_rows(values_only=True)]


def test_tc065_the_excel_has_one_sheet_13_columns_and_no_judgements(
    client: TestClient, engine: Engine, reviewed: dict[str, Any]
) -> None:
    case_id = confirmed(client, engine, reviewed)

    response = download(client, case_id)

    assert response.status_code == 200, response.text
    assert response.headers["content-type"] == (
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    )
    rows = sheet_rows(response.content)
    assert rows[0][0] == "No" and rows[0][12] == "Source Reference" and len(rows[0]) == 13
    assert len(rows) == 4
    flat = {str(value) for row in rows for value in row}
    assert not flat & {"ok", "warn", "check", "OK", "警告", "要確認"}  # 判定は入れない


def test_tc066_the_file_name_is_case_name_item_list_and_version(
    client: TestClient, engine: Engine, reviewed: dict[str, Any]
) -> None:
    case_id = confirmed(client, engine, reviewed)

    response = download(client, case_id)

    disposition = response.headers["content-disposition"]
    assert disposition.startswith("attachment;")
    assert f"filename*=UTF-8''{quote('確認中の案件_ItemList_v1.xlsx')}" in disposition


def test_tc068_a_manually_added_line_is_manual_input_in_the_source_column(
    client: TestClient, engine: Engine, reviewed: dict[str, Any]
) -> None:
    case_id = reviewed["case_id"]
    added = client.post(
        f"/api/v1/cases/{case_id}/items", json={"version": version_of(client, case_id)}
    )
    assert added.status_code == 201, added.text
    confirmed(client, engine, reviewed)

    rows = sheet_rows(download(client, case_id).content)

    assert rows[4][0] == 4 and rows[4][12] == "手入力"


def test_tc069_a_line_from_three_documents_joins_their_locations_once(
    client: TestClient, engine: Engine, reviewed: dict[str, Any]
) -> None:
    first = items_of(client, reviewed["case_id"])["lines"][0]["item_id"]
    with engine.begin() as connection:  # 1 行目の項目に、PDF と .eml の引用元も足す
        fields = dict(
            connection.execute(
                text("SELECT field_name, id FROM line_fields WHERE item_line_id = :l"),
                {"l": first},
            ).all()
        )
        for field, document, location in (
            ("qty", reviewed["spec"], "1 ページ 表 1 の 3 行目"),
            ("deliv", reviewed["mail"], "本文 7 行目"),
            ("unit", reviewed["mail"], "本文 7 行目"),
        ):
            connection.execute(
                text(
                    "INSERT INTO field_citations (id, line_field_id, document_id, location,"
                    " sort_order) VALUES (:id, :f, :d, :l, 1)"
                ),
                {"id": uuid.uuid4(), "f": fields[field], "d": document, "l": location},
            )
    case_id = confirmed(client, engine, reviewed)

    rows = sheet_rows(download(client, case_id).content)

    assert rows[1][12] == (
        f"{BOOK.name} Item List!E5; {SPEC.name} 1 ページ 表 1 の 3 行目; {MAIL.name} 本文 7 行目"
    )


def test_tc067_tc107_cases_that_are_not_confirmed_get_no_file(
    client: TestClient, engine: Engine, reviewed: dict[str, Any]
) -> None:
    case_id = reviewed["case_id"]
    responses = [download(client, case_id)]  # 確認中
    for status in ("未実行", "実行中", "失敗"):
        with engine.begin() as connection:
            connection.execute(
                text("UPDATE cases SET status = :s WHERE id = :c"), {"s": status, "c": case_id}
            )
        responses.append(download(client, case_id))

    for response in responses:
        assert response.status_code == 409, response.text
        assert response.json()["error"] == {
            "code": "E-STATE",
            "message": "確定済みの案件だけ出力できます",
            "details": [],
        }


def test_api23_an_unknown_case_is_not_found(client: TestClient, reviewed: dict[str, Any]) -> None:
    response = download(client, str(uuid.uuid4()))

    assert response.status_code == 404

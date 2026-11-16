"""品目の表・項目の詳細・PDF のページ画像（API-14〜API-16、07-api-ipo.md）。

TC-049〜TC-052 の backend の部分。確認中の案件は、本物の保存ツール（TOOL-10・TOOL-09・TOOL-12）で
サンプル 5 の書類とサンプル 4 の .eml から作る（LLM の代わりに、抽出の結果をテストが渡す）。
"""

import io
import uuid
from pathlib import Path
from typing import Any

import pypdfium2 as pdfium
import pytest
from fastapi.testclient import TestClient
from PIL import Image
from sqlalchemy import Engine, text

from app.agent.tools.documents import list_documents
from app.agent.tools.finish import finish_run
from app.agent.tools.save import extract_rows, mark_document
from app.agent.tools.validate import validate_workspace
from tests.fixtures.generate import FIXTURES_DIR
from tests.helpers.runs import new_case, start_reading, start_run
from tests.integration.conftest import login

BOOK = FIXTURES_DIR / "samples" / "05" / "ItemList_P-Refinery.xlsx"
SPEC = FIXTURES_DIR / "samples" / "05" / "TechSpec_P-Refinery.pdf"
MAIL = FIXTURES_DIR / "samples" / "04" / "RFQ_N-GasPlant.eml"
FIELDS = ["desc", "std", "grade", "od", "wt", "len", "end", "qty", "unit", "deliv", "rem"]


def item(
    value: str | None, source: dict[str, Any] | None, inch: str | None = None
) -> dict[str, Any]:
    return {
        "value": value,
        "sources": [source] if source else [],
        "unreadable": False,
        "inch_original": inch,
    }


def row(key: str, source: dict[str, Any], **values: str | None) -> dict[str, Any]:
    base: dict[str, str | None] = {
        "desc": "Line Pipe",
        "std": "API 5L",
        "grade": "X52",
        "od": "168.30",
        "wt": "7.11",
        "len": "12000.00",
        "end": "BE",
        "qty": "120",
        "unit": "本",
        "deliv": "2027-02-15",
        "rem": None,
    }
    base.update(values)
    items = {}
    for name, value in base.items():  # 引用元の文字列は、その項目の値（原本のとおり）
        items[name] = item(value, {**source, "text": value} if value else None)
    return {"row_key": key, "items": items}


@pytest.fixture
def reviewed(client: TestClient, engine: Engine, tmp_path: Path) -> dict[str, Any]:
    """確認中の案件。1 行目は .xlsx、2 行目は PDF（外径は inch から換算）、3 行目は .eml の本文。"""
    login(client)
    case_id = new_case(client, "確認中の案件", [BOOK, SPEC, MAIL])
    with engine.begin() as connection:
        connection.execute(text("UPDATE cases SET status = '実行中' WHERE id = :c"), {"c": case_id})
    ctx = start_run(engine, case_id, tmp_path)
    docs = {d["file_name"]: d["doc_id"] for d in list_documents(ctx)}
    book, spec, mail = docs[BOOK.name], docs[SPEC.name], docs[MAIL.name]
    for doc_id in (book, spec, mail):
        start_reading(ctx, doc_id)

    cell = {"doc_id": book, "location": "Item List!E5", "page": None}
    book_row = row("x1", cell)
    book_row["items"]["od"]["sources"][0]["text"] = "168.3"
    extract_rows(ctx, book, [book_row])
    page = {"doc_id": spec, "location": "1 ページ 表 1 の 3 行目", "page": 1}
    pdf_row = row("p1", page, desc="Seamless Pipe", od="114.30", wt="6.02")
    pdf_row["items"]["od"]["inch_original"] = '4.5"'
    pdf_row["items"]["od"]["sources"][0]["text"] = '4.5"'
    extract_rows(ctx, spec, [pdf_row])
    body = {"doc_id": mail, "location": "本文 7 行目", "page": None}
    mail_row = row("m1", body, desc="Elbow 90deg", od="219.10", wt="8.18", qty="20", deliv=None)
    mail_row["items"]["qty"]["sources"][0]["text"] = 'Elbow 90deg 6" x 20 pcs'
    extract_rows(ctx, mail, [mail_row])
    for doc_id in (book, spec, mail):
        mark_document(ctx, doc_id, "読込済")
    validate_workspace(ctx)
    with engine.begin() as connection:
        connection.execute(
            text("UPDATE runs SET refine_rounds = 2 WHERE id = :r"), {"r": ctx.run_id}
        )
    assert finish_run(ctx)["ok"] is True
    return {"case_id": case_id, "run": ctx, "book": book, "spec": spec, "mail": mail}


def items_of(client: TestClient, case_id: str) -> dict[str, Any]:
    response = client.get(f"/api/v1/cases/{case_id}/items")
    assert response.status_code == 200, response.text
    body: dict[str, Any] = response.json()
    return body


def detail(client: TestClient, case_id: str, item_id: str, field: str) -> dict[str, Any]:
    response = client.get(f"/api/v1/cases/{case_id}/items/{item_id}/fields/{field}/detail")
    assert response.status_code == 200, response.text
    body: dict[str, Any] = response.json()
    return body


def line_by_desc(body: dict[str, Any], desc: str) -> dict[str, Any]:
    for line in body["lines"]:
        if line["fields"][0]["value"] == desc:
            return dict(line)
    raise AssertionError(f"{desc} の行がありません")


# ---------------------------------------------------------------- API-14


def test_api14_returns_every_line_with_eleven_fields_in_order(
    client: TestClient, reviewed: dict[str, Any]
) -> None:
    body = items_of(client, reviewed["case_id"])

    assert [line["line_no"] for line in body["lines"]] == [1, 2, 3]
    for line in body["lines"]:
        assert [f["field_name"] for f in line["fields"]] == FIELDS
        assert all(f["item_id"] == line["item_id"] for f in line["fields"])
        assert line["is_manually_added"] is False
    labels = {line["fields"][0]["value"]: line["source_label"] for line in body["lines"]}
    assert labels == {
        "Line Pipe": BOOK.name,
        "Seamless Pipe": SPEC.name,
        "Elbow 90deg": MAIL.name,
    }
    assert body["case"]["status"] == "確認中" and body["case"]["needs_rerun"] is False
    assert body["latest_version"] is None
    assert body["last_run_finished_at"] is not None


def test_api14_counts_unresolved_warnings_and_checks(
    client: TestClient, engine: Engine, reviewed: dict[str, Any]
) -> None:
    body = items_of(client, reviewed["case_id"])
    cells = [f for line in body["lines"] for f in line["fields"]]
    warn = sum(f["judgement"] == "warn" and not f["confirmed"] for f in cells)
    check = sum(f["judgement"] == "check" and not f["confirmed"] for f in cells)
    assert warn >= 1  # 3 行目は納期が空欄（必須項目）
    assert body["unresolved_count"] == {"warn": warn, "check": check}

    with engine.begin() as connection:  # 確認済みにした警告は数えない（R-06-4）
        connection.execute(
            text(
                "UPDATE line_fields SET confirmed_at = now(), confirmed_comment = '納期は別途確認',"
                " confirmed_by = (SELECT id FROM users LIMIT 1)"
                " WHERE judgement = 'warn' AND field_name = 'deliv'"
            )
        )
    after = items_of(client, reviewed["case_id"])
    assert after["unresolved_count"]["warn"] == warn - 1


def test_api14_labels_a_manually_added_line_with_the_user_and_time(
    client: TestClient, engine: Engine, reviewed: dict[str, Any]
) -> None:
    with engine.begin() as connection:
        user_id, name = connection.execute(
            text("SELECT id, display_name FROM users ORDER BY login_name LIMIT 1")
        ).one()
        line_id = uuid.uuid4()
        connection.execute(
            text(
                "INSERT INTO item_lines (id, case_id, run_id, line_no, is_manually_added,"
                " added_by, added_at) VALUES (:id, :c, :r, 4, true, :u,"
                " '2026-11-12 01:25:00+00')"
            ),
            {"id": line_id, "c": reviewed["case_id"], "r": reviewed["run"].run_id, "u": user_id},
        )
        for field in FIELDS:
            connection.execute(
                text(
                    "INSERT INTO line_fields (id, item_line_id, field_name, is_manually_edited)"
                    " VALUES (:id, :l, :f, true)"
                ),
                {"id": uuid.uuid4(), "l": line_id, "f": field},
            )

    body = items_of(client, reviewed["case_id"])

    manual = body["lines"][3]
    assert manual["is_manually_added"] is True
    assert manual["source_label"] == f"手入力（{name}、2026-11-12 10:25）"  # R-09-5、日本時間
    assert all(f["manually_edited"] for f in manual["fields"])
    empty = detail(client, reviewed["case_id"], manual["item_id"], "desc")
    assert empty["citations"] == []


def test_api14_shows_the_latest_version_of_a_confirmed_case(
    client: TestClient, engine: Engine, reviewed: dict[str, Any]
) -> None:
    with engine.begin() as connection:
        user_id, name = connection.execute(
            text("SELECT id, display_name FROM users ORDER BY login_name LIMIT 1")
        ).one()
        for no in (1, 2):
            connection.execute(
                text(
                    "INSERT INTO case_versions (id, case_id, version_no, snapshot_data,"
                    " line_count, confirmed_by) VALUES (:id, :c, :n, '{}', 3, :u)"
                ),
                {"id": uuid.uuid4(), "c": reviewed["case_id"], "n": no, "u": user_id},
            )
        connection.execute(
            text("UPDATE cases SET status = '確定済み' WHERE id = :c"), {"c": reviewed["case_id"]}
        )

    body = items_of(client, reviewed["case_id"])

    assert body["latest_version"]["version_no"] == 2
    assert body["latest_version"]["confirmed_by_name"] == name


def test_api14_rejects_a_case_without_results_and_an_unknown_case(client: TestClient) -> None:
    login(client)
    case_id = client.post(
        "/api/v1/cases", json={"name": "未実行の案件", "received_date": "2026-11-13"}
    ).json()["case"]["id"]

    not_yet = client.get(f"/api/v1/cases/{case_id}/items")
    missing = client.get(f"/api/v1/cases/{uuid.uuid4()}/items")

    assert not_yet.status_code == 409
    assert not_yet.json()["error"] == {
        "code": "E-STATE",
        "message": "この案件にはまだ結果がありません",
        "details": [],
    }
    assert missing.status_code == 404 and missing.json()["error"]["code"] == "E-NOT-FOUND"


# ---------------------------------------------------------------- API-15 と TC-049〜TC-052


def test_tc049_pdf_citation_returns_the_page_and_its_image(
    client: TestClient, reviewed: dict[str, Any]
) -> None:
    line = line_by_desc(items_of(client, reviewed["case_id"]), "Seamless Pipe")

    body = detail(client, reviewed["case_id"], line["item_id"], "wt")

    assert body["citations"] == [
        {
            "document_id": reviewed["spec"],
            "file_name": SPEC.name,
            "kind": "pdf",
            "location": "1 ページ 表 1 の 3 行目",
            "page": 1,
            "text_snippet": "6.02",
        }
    ]
    image = client.get(f"/api/v1/documents/{reviewed['spec']}/pages/1.png")
    assert image.status_code == 200
    assert image.headers["content-type"] == "image/png"
    with Image.open(io.BytesIO(image.content)) as png:
        assert png.format == "PNG"
        assert max(png.size) == 1600  # 長辺 1600px
        original = pdfium.PdfDocument(SPEC.read_bytes())
        width, height = original[0].get_size()
        assert (png.width > png.height) == (width > height)


def test_tc050_xlsx_citation_returns_sheet_cell_and_value(
    client: TestClient, reviewed: dict[str, Any]
) -> None:
    line = line_by_desc(items_of(client, reviewed["case_id"]), "Line Pipe")

    body = detail(client, reviewed["case_id"], line["item_id"], "od")

    assert body["citations"] == [
        {
            "document_id": reviewed["book"],
            "file_name": BOOK.name,
            "kind": "xlsx",
            "location": "Item List!E5",
            "page": None,
            "text_snippet": "168.3",
        }
    ]


def test_tc051_eml_citation_returns_the_body_line(
    client: TestClient, reviewed: dict[str, Any]
) -> None:
    line = line_by_desc(items_of(client, reviewed["case_id"]), "Elbow 90deg")

    body = detail(client, reviewed["case_id"], line["item_id"], "qty")

    assert body["citations"] == [
        {
            "document_id": reviewed["mail"],
            "file_name": MAIL.name,
            "kind": "eml",
            "location": "本文 7 行目",
            "page": None,
            "text_snippet": 'Elbow 90deg 6" x 20 pcs',
        }
    ]


def test_tc052_converted_outside_diameter_carries_the_original_inch_notation(
    client: TestClient, reviewed: dict[str, Any]
) -> None:
    line = line_by_desc(items_of(client, reviewed["case_id"]), "Seamless Pipe")
    od = line["fields"][FIELDS.index("od")]

    body = detail(client, reviewed["case_id"], line["item_id"], "od")

    assert od["value"] == "114.30" and od["inch_original"] == '4.5"'
    assert body["field"]["inch_original"] == '4.5"'
    assert body["citations"][0]["text_snippet"] == '4.5"' and body["citations"][0]["page"] == 1


def test_api15_returns_conflicting_candidates_and_the_history_oldest_first(
    client: TestClient, engine: Engine, reviewed: dict[str, Any]
) -> None:
    line = line_by_desc(items_of(client, reviewed["case_id"]), "Line Pipe")
    with engine.begin() as connection:
        field_id, value = connection.execute(
            text(
                "SELECT id, value FROM line_fields WHERE item_line_id = :l AND field_name = 'qty'"
            ),
            {"l": line["item_id"]},
        ).one()
        user_id, name = connection.execute(
            text("SELECT id, display_name FROM users ORDER BY login_name LIMIT 1")
        ).one()
        connection.execute(
            text(
                "INSERT INTO field_conflicts (id, line_field_id, candidate_value, document_id,"
                " location, page, text_snippet) VALUES (:id, :f, '122', :d,"
                " '1 ページ 3 行目', 1, 'Qty 122')"
            ),
            {"id": uuid.uuid4(), "f": field_id, "d": reviewed["spec"]},
        )
        for minutes, after in ((10, "121"), (5, "122")):
            connection.execute(
                text(
                    "INSERT INTO field_histories (id, line_field_id, user_id, action_type,"
                    " before_value, after_value, created_at) VALUES (:id, :f, :u, 'edit',"
                    " :b, :a, now() - make_interval(mins => :m))"
                ),
                {
                    "id": uuid.uuid4(),
                    "f": field_id,
                    "u": user_id,
                    "b": value,
                    "a": after,
                    "m": minutes,
                },
            )

    body = detail(client, reviewed["case_id"], line["item_id"], "qty")

    assert [
        (c["candidate_value"], c["file_name"], c["location"], c["page"], c["text_snippet"])
        for c in body["conflicts"]
    ] == [("122", SPEC.name, "1 ページ 3 行目", 1, "Qty 122")]
    assert [(h["after_value"], h["user_name"]) for h in body["histories"]] == [
        ("121", name),
        ("122", name),
    ]
    assert body["field"]["field_name"] == "qty" and body["field"]["confirmed_by_name"] is None


def test_api15_rejects_unknown_lines_and_field_names(
    client: TestClient, reviewed: dict[str, Any]
) -> None:
    line = items_of(client, reviewed["case_id"])["lines"][0]
    base = f"/api/v1/cases/{reviewed['case_id']}/items"

    unknown_line = client.get(f"{base}/{uuid.uuid4()}/fields/od/detail")
    unknown_field = client.get(f"{base}/{line['item_id']}/fields/price/detail")

    assert unknown_line.status_code == 404
    assert unknown_line.json()["error"]["code"] == "E-NOT-FOUND"
    assert unknown_field.status_code == 400
    assert unknown_field.json()["error"]["code"] == "E-VALIDATION"


# ---------------------------------------------------------------- API-16


def test_api16_rejects_pages_out_of_range_and_documents_that_are_not_pdf(
    client: TestClient, reviewed: dict[str, Any]
) -> None:
    pages = pdfium.PdfDocument(SPEC.read_bytes())
    last = len(pages)

    beyond = client.get(f"/api/v1/documents/{reviewed['spec']}/pages/{last + 1}.png")
    zero = client.get(f"/api/v1/documents/{reviewed['spec']}/pages/0.png")
    workbook = client.get(f"/api/v1/documents/{reviewed['book']}/pages/1.png")
    missing = client.get(f"/api/v1/documents/{uuid.uuid4()}/pages/1.png")

    for response in (beyond, zero, workbook, missing):
        assert response.status_code == 404, response.text
        assert response.json()["error"]["code"] == "E-NOT-FOUND"


def test_api16_requires_login(client: TestClient, reviewed: dict[str, Any]) -> None:
    client.delete("/api/v1/sessions/current")

    response = client.get(f"/api/v1/documents/{reviewed['spec']}/pages/1.png")

    assert response.status_code == 401

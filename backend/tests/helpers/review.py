"""確認中の案件を作る（API-14〜API-20 の結合テストが共通に使う）。

本物の保存ツール（TOOL-10・TOOL-09・TOOL-12）で、サンプル 5 の書類とサンプル 4 の .eml から作る
（LLM の代わりに、抽出の結果をテストが渡す）。
"""

from pathlib import Path
from typing import Any

from fastapi.testclient import TestClient
from sqlalchemy import Engine, text

from app.agent.tools.documents import list_documents
from app.agent.tools.finish import finish_run
from app.agent.tools.save import extract_rows, mark_document
from app.agent.tools.validate import validate_workspace
from tests.conftest import login
from tests.fixtures.generate import FIXTURES_DIR
from tests.helpers.runs import new_case, start_reading, start_run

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


def make_reviewed(client: TestClient, engine: Engine, tmp_path: Path) -> dict[str, Any]:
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
    """API-14 の応答。"""
    response = client.get(f"/api/v1/cases/{case_id}/items")
    assert response.status_code == 200, response.text
    body: dict[str, Any] = response.json()
    return body

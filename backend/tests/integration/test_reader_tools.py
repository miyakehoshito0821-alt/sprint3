"""書類を読むツール TOOL-01〜TOOL-05（03-agent.md、GR-02, GR-03、R-03-5）と TC-130 の 2 行目。

実行の開始（T-07 と T-08 の登録）は Task 19 のハーネスが行う。ここでは SQL で用意する。
"""

import io
import os
import stat
import uuid
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from PIL import Image
from sqlalchemy import Engine, text

from app.agent.tools.context import RunContext, ToolError
from app.agent.tools.documents import list_documents
from app.agent.tools.eml import expand_eml
from app.agent.tools.readers import read_pdf_page_image, read_pdf_text, read_xlsx
from tests.fixtures.generate import FIXTURES_DIR
from tests.integration.conftest import login

SAMPLES = FIXTURES_DIR / "samples"
SPECIAL = FIXTURES_DIR / "special"


def new_case(client: TestClient, name: str, files: list[Path]) -> str:
    response = client.post("/api/v1/cases", json={"name": name, "received_date": "2026-11-13"})
    case_id: str = response.json()["case"]["id"]
    response = client.post(
        f"/api/v1/cases/{case_id}/documents",
        data={"version": "1"},
        files=[("files", (path.name, path.read_bytes())) for path in files],
    )
    assert response.status_code == 201, response.text
    return case_id


def start_run(engine: Engine, case_id: str, tmp_path: Path) -> RunContext:
    """実行を 1 つ作り、その時点の案件の書類を T-08 に未読込で登録する（Task 19 の代わり）。"""
    run_id = f"run_20261115_100000_{uuid.uuid4().hex[:4]}"
    with engine.begin() as connection:
        user_id = connection.execute(text("SELECT id FROM users LIMIT 1")).scalar_one()
        connection.execute(
            text("INSERT INTO runs (id, case_id, trace_path, started_by) VALUES (:r, :c, :t, :u)"),
            {"r": run_id, "c": case_id, "t": str(tmp_path / f"{run_id}.jsonl"), "u": user_id},
        )
        connection.execute(
            text(
                "INSERT INTO run_documents (run_id, document_id)"
                " SELECT :r, id FROM documents WHERE case_id = :c"
            ),
            {"r": run_id, "c": case_id},
        )
    return RunContext(
        engine=engine,
        run_id=run_id,
        case_id=uuid.UUID(case_id),
        document_root=tmp_path / "documents",
    )


def doc_id(ctx: RunContext, file_name: str) -> str:
    return next(d["doc_id"] for d in list_documents(ctx) if d["file_name"] == file_name)


@pytest.fixture
def logged_in(client: TestClient) -> TestClient:
    login(client)
    return client


def test_tool01_lists_the_documents_of_the_run(
    logged_in: TestClient, engine: Engine, tmp_path: Path
) -> None:
    case_id = new_case(
        logged_in,
        "一覧の案件",
        [
            SAMPLES / "01" / "ItemList_K-Plant_Piping.xlsx",
            SAMPLES / "02" / "RFQ_L-Pipeline_Spec.pdf",
        ],
    )
    ctx = start_run(engine, case_id, tmp_path)

    documents = {d["file_name"]: d for d in list_documents(ctx)}

    assert set(documents) == {"ItemList_K-Plant_Piping.xlsx", "RFQ_L-Pipeline_Spec.pdf"}
    book = documents["ItemList_K-Plant_Piping.xlsx"]
    assert book["kind"] == "xlsx" and book["sheets"] == ["Item List"] and book["pages"] is None
    pdf = documents["RFQ_L-Pipeline_Spec.pdf"]
    assert pdf["kind"] == "pdf" and pdf["pages"] == 2 and pdf["sheets"] is None
    assert all(d["status"] == "未読込" and d["parent_doc_id"] is None for d in documents.values())
    assert all(uuid.UUID(d["doc_id"]) for d in documents.values())


def test_tool01_does_not_list_documents_added_after_the_run_started(
    logged_in: TestClient, engine: Engine, tmp_path: Path
) -> None:
    case_id = new_case(
        logged_in, "あとから足した案件", [SAMPLES / "01" / "ItemList_K-Plant_Piping.xlsx"]
    )
    ctx = start_run(engine, case_id, tmp_path)
    logged_in.post(
        f"/api/v1/cases/{case_id}/documents",
        data={"version": "2"},
        files=[("files", ("後.pdf", (SPECIAL / "no_items.pdf").read_bytes()))],
    )

    assert [d["file_name"] for d in list_documents(ctx)] == ["ItemList_K-Plant_Piping.xlsx"]


def test_tool02_reads_every_cell_with_its_address(
    logged_in: TestClient, engine: Engine, tmp_path: Path
) -> None:
    case_id = new_case(logged_in, "Excel の案件", [SAMPLES / "01" / "ItemList_K-Plant_Piping.xlsx"])
    ctx = start_run(engine, case_id, tmp_path)

    result = read_xlsx(ctx, doc_id(ctx, "ItemList_K-Plant_Piping.xlsx"), None, None)

    assert result["sheets"] == ["Item List"]
    cells = {(c["sheet"], c["address"]): c["value"] for c in result["cells"]}
    assert cells[("Item List", "A4")] == "Item No"
    assert cells[("Item List", "E5")] == "168.3"
    assert cells[("Item List", "G5")] == "12000"
    assert cells[("Item List", "K5")] == "2027/02/15"
    assert cells[("Item List", "J5")] == "本"
    assert ("Item List", "L5") not in cells  # 空のセルは返さない


def test_tool02_reads_only_the_range(logged_in: TestClient, engine: Engine, tmp_path: Path) -> None:
    case_id = new_case(logged_in, "範囲の案件", [SAMPLES / "01" / "ItemList_K-Plant_Piping.xlsx"])
    ctx = start_run(engine, case_id, tmp_path)

    result = read_xlsx(ctx, doc_id(ctx, "ItemList_K-Plant_Piping.xlsx"), "Item List", "D6:F6")

    assert result["cells"] == [
        {"sheet": "Item List", "address": "D6", "value": "X52"},
        {"sheet": "Item List", "address": "E6", "value": "219.1"},
        {"sheet": "Item List", "address": "F6", "value": "8.18"},
    ]


def test_tool02_rejects_an_unknown_sheet_and_a_pdf(
    logged_in: TestClient, engine: Engine, tmp_path: Path
) -> None:
    case_id = new_case(
        logged_in,
        "誤りの案件",
        [
            SAMPLES / "01" / "ItemList_K-Plant_Piping.xlsx",
            SAMPLES / "02" / "RFQ_L-Pipeline_Spec.pdf",
        ],
    )
    ctx = start_run(engine, case_id, tmp_path)

    with pytest.raises(ToolError) as sheet:
        read_xlsx(ctx, doc_id(ctx, "ItemList_K-Plant_Piping.xlsx"), "Sheet9", None)
    with pytest.raises(ToolError) as kind:
        read_xlsx(ctx, doc_id(ctx, "RFQ_L-Pipeline_Spec.pdf"), None, None)

    assert sheet.value.code == "INVALID_ARGUMENT"
    assert kind.value.code == "INVALID_ARGUMENT"


def test_tool02_file_that_cannot_be_opened_is_unreadable(
    logged_in: TestClient, engine: Engine, tmp_path: Path
) -> None:
    case_id = new_case(
        logged_in, "壊れた Excel の案件", [SAMPLES / "01" / "ItemList_K-Plant_Piping.xlsx"]
    )
    ctx = start_run(engine, case_id, tmp_path)
    target = doc_id(ctx, "ItemList_K-Plant_Piping.xlsx")
    with engine.connect() as connection:
        path = Path(
            connection.execute(
                text("SELECT storage_path FROM documents WHERE id = :d"), {"d": target}
            ).scalar_one()
        )
    path.chmod(0o640)
    path.write_bytes(b"PK\x03\x04 broken")

    with pytest.raises(ToolError) as error:
        read_xlsx(ctx, target, None, None)

    assert error.value.code == "FILE_UNREADABLE"


def test_tool03_reads_text_by_page(logged_in: TestClient, engine: Engine, tmp_path: Path) -> None:
    case_id = new_case(logged_in, "PDF の案件", [SAMPLES / "02" / "RFQ_L-Pipeline_Spec.pdf"])
    ctx = start_run(engine, case_id, tmp_path)

    pages = read_pdf_text(ctx, doc_id(ctx, "RFQ_L-Pipeline_Spec.pdf"), 1, 2)

    assert [p["page"] for p in pages] == [1, 2]
    assert "323.9" in pages[0]["text"] and "50 本" in pages[0]["text"]
    assert "60.3" in pages[1]["text"]
    assert pages[0]["char_count"] == len("".join(pages[0]["text"].split()))


def test_tool03_scanned_page_has_no_characters(
    logged_in: TestClient, engine: Engine, tmp_path: Path
) -> None:
    case_id = new_case(logged_in, "スキャンの案件", [SAMPLES / "03" / "RFQ_M-Scan.pdf"])
    ctx = start_run(engine, case_id, tmp_path)

    pages = read_pdf_text(ctx, doc_id(ctx, "RFQ_M-Scan.pdf"), 1, 1)

    assert pages == [{"page": 1, "text": "", "char_count": 0}]


@pytest.mark.parametrize(("page_from", "page_to"), [(1, 11), (0, 1), (2, 1), (3, 3)])
def test_tool03_rejects_more_than_ten_pages_or_pages_outside_the_document(
    logged_in: TestClient, engine: Engine, tmp_path: Path, page_from: int, page_to: int
) -> None:
    case_id = new_case(logged_in, "範囲外の案件", [SAMPLES / "02" / "RFQ_L-Pipeline_Spec.pdf"])
    ctx = start_run(engine, case_id, tmp_path)

    with pytest.raises(ToolError) as error:
        read_pdf_text(ctx, doc_id(ctx, "RFQ_L-Pipeline_Spec.pdf"), page_from, page_to)

    assert error.value.code == "INVALID_ARGUMENT"


def test_tool03_broken_pdf_is_unreadable(
    logged_in: TestClient, engine: Engine, tmp_path: Path
) -> None:
    case_id = new_case(logged_in, "壊れた PDF の案件", [SPECIAL / "broken.pdf"])
    ctx = start_run(engine, case_id, tmp_path)

    with pytest.raises(ToolError) as error:
        read_pdf_text(ctx, doc_id(ctx, "broken.pdf"), 1, 1)

    assert error.value.code == "FILE_UNREADABLE"


def test_tool04_renders_a_page_as_png_up_to_2000px(
    logged_in: TestClient, engine: Engine, tmp_path: Path
) -> None:
    case_id = new_case(logged_in, "画像の案件", [SAMPLES / "03" / "RFQ_M-Scan.pdf"])
    ctx = start_run(engine, case_id, tmp_path)

    result = read_pdf_page_image(ctx, doc_id(ctx, "RFQ_M-Scan.pdf"), 1)

    assert result["page"] == 1
    image = Image.open(io.BytesIO(result["image"]))
    assert image.format == "PNG"
    assert max(image.size) == 2000


def test_tool04_broken_pdf_is_unreadable(
    logged_in: TestClient, engine: Engine, tmp_path: Path
) -> None:
    case_id = new_case(logged_in, "壊れた PDF の画像の案件", [SPECIAL / "broken.pdf"])
    ctx = start_run(engine, case_id, tmp_path)

    with pytest.raises(ToolError) as error:
        read_pdf_page_image(ctx, doc_id(ctx, "broken.pdf"), 1)

    assert error.value.code == "FILE_UNREADABLE"


def test_tool05_expands_body_and_attachments(
    logged_in: TestClient, engine: Engine, tmp_path: Path
) -> None:
    case_id = new_case(logged_in, "メールの案件", [SAMPLES / "04" / "RFQ_N-GasPlant.eml"])
    ctx = start_run(engine, case_id, tmp_path)
    mail = doc_id(ctx, "RFQ_N-GasPlant.eml")

    result = expand_eml(ctx, mail)

    assert result["subject"] == "【見積依頼】N 社ガスプラント向け配管材"
    assert "procurement@epc-n.example" in result["from"]
    assert result["date"] == "Mon, 02 Nov 2026 09:30:00 +0900"
    deliv = next(b for b in result["body_lines"] if "受注後 10 週" in b["text"])
    assert deliv["line"] == 6
    attachments = {a["file_name"]: a for a in result["attachments"]}
    assert attachments["ItemList_N.xlsx"]["kind"] == "xlsx"
    assert attachments["ItemList_N.xlsx"]["supported"] is True
    assert attachments["Drawing_Notes.docx"]["kind"] == "attachment_unsupported"
    assert attachments["Drawing_Notes.docx"]["supported"] is False

    listed = {d["file_name"]: d for d in list_documents(ctx)}
    assert set(listed) == {"RFQ_N-GasPlant.eml", "ItemList_N.xlsx", "Drawing_Notes.docx"}
    assert listed["ItemList_N.xlsx"]["parent_doc_id"] == mail
    assert listed["ItemList_N.xlsx"]["status"] == "未読込"
    assert listed["Drawing_Notes.docx"]["status"] == "スキップ"
    with engine.connect() as connection:
        reason = connection.execute(
            text("SELECT skip_reason FROM run_documents WHERE document_id = :d"),
            {"d": attachments["Drawing_Notes.docx"]["doc_id"]},
        ).scalar_one()
        stored = connection.execute(
            text("SELECT storage_path, uploaded_by FROM documents WHERE parent_document_id = :p"),
            {"p": mail},
        ).all()
    assert reason == "対応しない形式の添付"
    assert len(stored) == 2 and all(row.uploaded_by is None for row in stored)
    for row in stored:  # 原本は書き換えられない権限で置く（GR-03）
        assert not os.stat(row.storage_path).st_mode & (stat.S_IWUSR | stat.S_IWGRP | stat.S_IWOTH)

    cells = read_xlsx(ctx, attachments["ItemList_N.xlsx"]["doc_id"], "Item List", "E5:E5")
    assert cells["cells"] == [{"sheet": "Item List", "address": "E5", "value": "114.3"}]


def test_tool05_twice_does_not_add_the_attachments_again(
    logged_in: TestClient, engine: Engine, tmp_path: Path
) -> None:
    case_id = new_case(logged_in, "二度展開する案件", [SAMPLES / "04" / "RFQ_N-GasPlant.eml"])
    ctx = start_run(engine, case_id, tmp_path)
    mail = doc_id(ctx, "RFQ_N-GasPlant.eml")

    first = expand_eml(ctx, mail)
    second = expand_eml(ctx, mail)

    assert first["attachments"] == second["attachments"]
    assert len(list_documents(ctx)) == 3


def test_tc130_doc_id_outside_the_run_is_rejected(
    logged_in: TestClient, engine: Engine, tmp_path: Path
) -> None:
    mine = new_case(logged_in, "自分の案件", [SAMPLES / "01" / "ItemList_K-Plant_Piping.xlsx"])
    other = new_case(logged_in, "別の案件", [SAMPLES / "01" / "ItemList_K-Plant_Piping.xlsx"])
    ctx = start_run(engine, mine, tmp_path)
    other_ctx = start_run(engine, other, tmp_path)
    foreign = doc_id(other_ctx, "ItemList_K-Plant_Piping.xlsx")

    for call in (
        lambda: read_xlsx(ctx, foreign, None, None),
        lambda: read_pdf_text(ctx, foreign, 1, 1),
        lambda: read_pdf_page_image(ctx, foreign, 1),
        lambda: expand_eml(ctx, foreign),
        lambda: read_xlsx(ctx, "not-a-uuid", None, None),
    ):
        with pytest.raises(ToolError) as error:
            call()
        assert error.value.code == "DOC_NOT_IN_RUN"

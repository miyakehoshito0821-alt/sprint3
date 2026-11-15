"""テストデータの検査（09-verification.md 冒頭、03-agent.md EVAL-01〜EVAL-08、R-05-1〜R-05-5）。

正解 JSON の形と、各サンプルが EVAL の入力例のとおりの特徴を持つことを確かめる。
"""

import email
import email.policy
import io
import json
import re
import zipfile
from decimal import Decimal, InvalidOperation
from email.message import EmailMessage
from pathlib import Path
from typing import Any

import pypdfium2 as pdfium
import pytest
from openpyxl import load_workbook

from app.domain.documents import kind_of, pdf_is_scanned, pdf_page_count
from tests.fixtures.generate import FIELDS, FIXTURES_DIR, generate

SAMPLES = FIXTURES_DIR / "samples"
SPECIAL = FIXTURES_DIR / "special"
SAMPLE_IDS = ["01", "02", "03", "04", "05"]
DELIVERY = re.compile(r"^(\d{4}-\d{2}-\d{2}|ARO \d+ weeks)$")
REQUIRED = ["od", "wt", "grade", "qty", "deliv"]  # R-06-1 (a)


def expected(sample: str) -> dict[str, Any]:
    data: dict[str, Any] = json.loads((SAMPLES / sample / "expected.json").read_text("utf-8"))
    return data


def is_mm(value: str) -> bool:
    """mm の数字の文字列（小数第 2 位まで）。"""
    try:
        number = Decimal(value)
    except InvalidOperation:
        return False
    exponent = number.as_tuple().exponent
    return number > 0 and isinstance(exponent, int) and exponent >= -2


def text_of(path: Path) -> str:
    document = pdfium.PdfDocument(path.read_bytes())
    try:
        return "\n".join(page.get_textpage().get_text_range() for page in document)
    finally:
        document.close()


def xlsx_rows(content: bytes) -> list[tuple[Any, ...]]:
    workbook = load_workbook(io.BytesIO(content), read_only=True)
    return [row for sheet in workbook.worksheets for row in sheet.iter_rows(values_only=True)]


@pytest.mark.parametrize("sample", SAMPLE_IDS)
def test_fixtures_expected_json_follows_the_13_columns(sample: str) -> None:
    data = expected(sample)
    assert data["sample"] == sample
    assert data["lines"], "品目が 1 行以上ある"
    for number, row in enumerate(data["lines"], start=1):
        assert row["no"] == number
        assert set(row) - {"expect"} == {"no", *FIELDS, "source"}  # R-05-1。価格の列は無い
        assert row["source"] and all(isinstance(s, str) and s for s in row["source"])  # R-05-7
        for field in ("od", "wt"):  # R-05-2
            assert row[field] is None or is_mm(row[field]), (number, field, row[field])
        length = row["len"]  # R-05-3
        if length is not None and length not in {"SRL", "DRL"} and not is_mm(length):
            assert row["expect"]["len"]["rule"] == "length_unparsed"
        assert row["unit"] in {"本", "m", "t"}  # R-05-4
        assert row["qty"] is None or Decimal(row["qty"]) > 0
        assert row["deliv"] is None or DELIVERY.match(row["deliv"]), row["deliv"]  # R-05-5
        for field in REQUIRED:  # 必須項目の欠けは、正解でも警告として書いてある
            if row[field] is None:
                assert row["expect"][field]["judge"] == "warn"


@pytest.mark.parametrize("sample", SAMPLE_IDS)
def test_fixtures_every_document_is_accepted_by_upload(sample: str) -> None:
    for name in expected(sample)["documents"]:
        assert kind_of(name, (SAMPLES / sample / name).read_bytes()) is not None, name


def test_fixtures_sample_01_is_a_single_xlsx() -> None:
    assert expected("01")["documents"] == ["ItemList_K-Plant_Piping.xlsx"]
    rows = xlsx_rows((SAMPLES / "01" / "ItemList_K-Plant_Piping.xlsx").read_bytes())
    assert [r[0] for r in rows[4:]] == [1, 2, 3, 4, 5, 6]


def test_fixtures_sample_02_is_a_pdf_with_text() -> None:
    path = SAMPLES / "02" / "RFQ_L-Pipeline_Spec.pdf"
    assert pdf_page_count(path.read_bytes()) == 2
    assert not pdf_is_scanned(path.read_bytes())
    text = text_of(path)
    assert "323.9" in text and "12 weeks ARO" in text and "本" in text


def test_fixtures_sample_03_is_a_scanned_pdf_with_one_faded_od() -> None:
    content = (SAMPLES / "03" / "RFQ_M-Scan.pdf").read_bytes()
    assert pdf_page_count(content) == 1
    assert pdf_is_scanned(content)
    faded = [
        (row["no"], field)
        for row in expected("03")["lines"]
        for field, rule in row.get("expect", {}).items()
        if rule.get("rule") == "unreadable"
    ]
    assert faded == [(2, "od")]


def attachments(message: EmailMessage) -> dict[str, bytes]:
    found = {}
    for part in message.walk():
        name = part.get_filename()
        if name:
            payload = part.get_payload(decode=True)
            assert isinstance(payload, bytes)
            found[name] = payload
    return found


def test_fixtures_sample_04_is_an_eml_with_supported_and_unsupported_attachments() -> None:
    content = (SAMPLES / "04" / "RFQ_N-GasPlant.eml").read_bytes()
    message = email.message_from_bytes(content, policy=email.policy.default)
    assert isinstance(message, EmailMessage)
    found = attachments(message)
    assert set(found) == {"ItemList_N.xlsx", "Drawing_Notes.docx"}
    assert kind_of("ItemList_N.xlsx", found["ItemList_N.xlsx"]) == "xlsx"
    assert kind_of("Drawing_Notes.docx", found["Drawing_Notes.docx"]) is None
    body = message.get_body(("plain",))
    assert body is not None and "受注後 10 週" in body.get_content()
    assert {row["deliv"] for row in expected("04")["lines"]} == {"ARO 10 weeks"}


def test_fixtures_sample_05_mixes_inch_conflict_mismatch_and_missing_delivery() -> None:
    data = expected("05")
    rows = xlsx_rows((SAMPLES / "05" / "ItemList_P-Refinery.xlsx").read_bytes())
    assert '4.5"' in rows[4] and '0.237"' in rows[4]  # inch 表記
    assert "Qty 42" in text_of(SAMPLES / "05" / "TechSpec_P-Refinery.pdf")  # Excel は 40
    rules = {
        (row["no"], field): rule.get("rule")
        for row in data["lines"]
        for field, rule in row.get("expect", {}).items()
    }
    assert rules[(3, "qty")] == "d"  # 書類どうしの数量の食い違い
    assert rules[(4, "grade")] == "c"  # 規格とグレードの不整合
    assert rules[(6, "od")] == "b"  # 外径と肉厚の取り違え
    assert rules[(5, "deliv")] == "a"  # 納期の記載なし
    conflict = data["lines"][2]
    assert conflict["qty"] is None
    assert [c["value"] for c in conflict["expect"]["qty"]["candidates"]] == ["40", "42"]
    assert data["lines"][0]["od"] == "114.3"  # 4.5" を mm に換算


def test_fixtures_special_documents() -> None:
    broken = (SPECIAL / "broken.pdf").read_bytes()
    assert kind_of("broken.pdf", broken) == "pdf"
    assert pdf_page_count(broken) is None  # 受け付けるが開けない（EVAL-07）
    no_items = SPECIAL / "no_items.pdf"
    assert not pdf_is_scanned(no_items.read_bytes())
    assert "no line items" in text_of(no_items)
    for count in (200, 201):  # 品目は 5 行目から
        rows = xlsx_rows((SPECIAL / f"rows_{count}.xlsx").read_bytes())
        assert len(rows) - 4 == count


def test_fixtures_regenerating_gives_identical_files(tmp_path: Path) -> None:
    generate(tmp_path)

    committed = sorted(
        p.relative_to(FIXTURES_DIR)
        for p in FIXTURES_DIR.rglob("*")
        if p.is_file() and p.parent.name != "__pycache__" and p.suffix != ".py"
    )
    produced = sorted(p.relative_to(tmp_path) for p in tmp_path.rglob("*") if p.is_file())
    assert produced == committed
    for path in produced:
        assert (tmp_path / path).read_bytes() == (FIXTURES_DIR / path).read_bytes(), path


def test_fixtures_xlsx_zip_entries_have_a_fixed_time() -> None:
    content = (SAMPLES / "01" / "ItemList_K-Plant_Piping.xlsx").read_bytes()
    with zipfile.ZipFile(io.BytesIO(content)) as archive:
        assert {info.date_time for info in archive.infolist()} == {(2026, 11, 1, 0, 0, 0)}

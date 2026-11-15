"""テストデータの生成（09-verification.md 冒頭、03-agent.md EVAL-01〜EVAL-08）。

架空の顧客・案件のサンプル 5 案件の書類一式と、手で決めた正解の Item List（expected.json）、
特殊な書類（壊れた PDF・品目の無い PDF・200 行と 201 行の .xlsx）を作る。
社外秘の実データは使わない。

流し直すと同じバイト列のファイルができる（日時・汚れの点・zip の時刻・MIME の境界を固定している）。

    docker compose exec backend uv run python -m tests.fixtures.generate
"""

import io
import json
import re
import sys
import zipfile
from collections.abc import Iterator
from datetime import datetime
from email.message import EmailMessage
from email.policy import SMTP
from pathlib import Path
from typing import Any

import pypdfium2 as pdfium
from openpyxl import Workbook
from PIL import ImageDraw, ImageFilter
from reportlab.lib.pagesizes import A4
from reportlab.lib.utils import ImageReader
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.cidfonts import UnicodeCIDFont
from reportlab.pdfgen import canvas

FIXTURES_DIR = Path(__file__).resolve().parent
FIXED_ZIP_TIME = (2026, 11, 1, 0, 0, 0)
FIXED_DATETIME = datetime(2026, 11, 1, 0, 0, 0)
JP_FONT = "HeiseiKakuGo-W5"
pdfmetrics.registerFont(UnicodeCIDFont(JP_FONT))

FIELDS = ["desc", "std", "grade", "od", "wt", "len", "end", "qty", "unit", "deliv", "rem"]
HEADER = [
    "Item No",
    "Description",
    "Standard",
    "Grade",
    "OD",
    "WT",
    "Length",
    "End",
    "Qty",
    "Unit",
    "Delivery",
    "Remarks",
]
# PDF の表は数量と単位を 1 つの欄に書く（例: 「50 本」）。pdfium は 1 文字だけの CID の文字列を
# 取り出さないため、単位の「本」を 1 つの欄に単独で置かない。列の x 位置（pt）。
# スキャンの PDF は画像にするときに日本語の字形が描けない（コンテナに日本語のフォントが無い）ので、
# 日本語を使わない
PDF_HEADER = [h for h in HEADER if h != "Unit"]
PDF_COLUMNS = [30, 62, 132, 192, 232, 272, 307, 347, 372, 427, 497]

Row = list[Any]
Page = list[str | Row]


# ---------------------------------------------------------------- 書き出しの部品


def _normalize_zip(data: bytes) -> bytes:
    """zip の各エントリの時刻と、docProps/core.xml の日時を固定して詰め直す。"""
    out = io.BytesIO()
    with (
        zipfile.ZipFile(io.BytesIO(data)) as source,
        zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as target,
    ):
        for info in source.infolist():
            content = source.read(info.filename)
            if info.filename == "docProps/core.xml":
                content = re.sub(
                    rb"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z", b"2026-11-01T00:00:00Z", content
                )
            entry = zipfile.ZipInfo(info.filename, date_time=FIXED_ZIP_TIME)
            entry.compress_type = zipfile.ZIP_DEFLATED
            target.writestr(entry, content)
    return out.getvalue()


def xlsx(sheets: dict[str, list[Row]]) -> bytes:
    workbook = Workbook()
    for index, (title, rows) in enumerate(sheets.items()):
        sheet = workbook.worksheets[0] if index == 0 else workbook.create_sheet()
        sheet.title = title
        for row in rows:
            sheet.append(row)
    workbook.properties.creator = "fixtures"
    workbook.properties.created = FIXED_DATETIME
    workbook.properties.modified = FIXED_DATETIME
    buffer = io.BytesIO()
    workbook.save(buffer)
    return _normalize_zip(buffer.getvalue())


def docx_bytes(text: str) -> bytes:
    """対応しない形式の添付（.docx）。中身は最小の Word 文書。"""
    content_types = (
        '<?xml version="1.0"?>'
        '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"/>'
    )
    document = (
        '<?xml version="1.0"?>'
        '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
        f"<w:body><w:p><w:r><w:t>{text}</w:t></w:r></w:p></w:body></w:document>"
    )
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as archive:
        for name, body in [("[Content_Types].xml", content_types), ("word/document.xml", document)]:
            entry = zipfile.ZipInfo(name, date_time=FIXED_ZIP_TIME)
            entry.compress_type = zipfile.ZIP_DEFLATED
            archive.writestr(entry, body)
    return out.getvalue()


def _draw_pages(
    pdf: canvas.Canvas, pages: list[Page], faded: tuple[int, int, int] | None = None
) -> None:
    """1 ページ = 行の並び。文字列は 1 行の文、リストは表の 1 行（PDF_COLUMNS の位置に置く）。

    faded = (ページ, 行, 列) のセルは書かない（スキャンのかすれ。汚れは scanned_pdf が足す）。
    """
    for page_no, lines in enumerate(pages):
        pdf.setFont(JP_FONT, 8)
        y = A4[1] - 60
        for line_no, item in enumerate(lines):
            if isinstance(item, str):
                pdf.drawString(30, y, item)
            else:
                for column, (x, value) in enumerate(zip(PDF_COLUMNS, item, strict=False)):
                    if faded != (page_no, line_no, column):
                        pdf.drawString(x, y, str(value))
            y -= 15
        pdf.showPage()


def text_pdf(pages: list[Page]) -> bytes:
    """文字を持つ PDF。日本語も取り出せるよう CID フォントで書く。"""
    buffer = io.BytesIO()
    pdf = canvas.Canvas(buffer, pagesize=A4, invariant=1)
    _draw_pages(pdf, pages)
    pdf.save()
    return buffer.getvalue()


def _specks(seed: int) -> Iterator[int]:
    """汚れの点の位置に使う、決まった数の並び（線形合同法。暗号には使わない）。"""
    state = seed
    while True:
        state = (state * 1103515245 + 12345) % 2**31
        yield state


def scanned_pdf(page: Page, faded: tuple[int, int]) -> bytes:
    """文字を持たない（画像だけの）PDF。文字の PDF を画像にし、汚れとかすれを足して貼り直す。"""
    source = io.BytesIO()
    pdf = canvas.Canvas(source, pagesize=A4, invariant=1)
    _draw_pages(pdf, [page], faded=(0, *faded))
    pdf.save()
    document = pdfium.PdfDocument(source.getvalue())
    image = document[0].render(scale=150 / 72, grayscale=True).to_pil().convert("L")
    document.close()
    draw = ImageDraw.Draw(image)
    numbers = _specks(20261103)
    width, height = image.size
    for _ in range(2500):  # 全体のごみ
        draw.point((next(numbers) % width, next(numbers) % height), fill=150)
    x = int(PDF_COLUMNS[faded[1]] * 150 / 72)
    y = int((A4[1] - (A4[1] - 60 - faded[0] * 15)) * 150 / 72)
    for _ in range(220):  # かすれ: 値の欄に、読めない灰色の汚れだけが残っている
        draw.point((x + next(numbers) % 60, y - 18 + next(numbers) % 22), fill=170)
    image = image.filter(ImageFilter.GaussianBlur(0.5))
    png = io.BytesIO()
    image.save(png, format="PNG")
    buffer = io.BytesIO()
    out = canvas.Canvas(buffer, pagesize=A4, invariant=1)
    out.drawImage(ImageReader(png), 0, 0, width=A4[0], height=A4[1])
    out.showPage()
    out.save()
    return buffer.getvalue()


def eml_bytes(
    subject: str, body: str, attachments: list[tuple[str, str, bytes]], message_id: str
) -> bytes:
    message = EmailMessage()
    message["From"] = "Procurement <procurement@epc-n.example>"
    message["To"] = "Sales <sales@pipe-maker.example>"
    message["Subject"] = subject
    message["Date"] = "Mon, 02 Nov 2026 09:30:00 +0900"
    message["Message-ID"] = f"<{message_id}@epc-n.example>"
    message.set_content(body)
    for file_name, mime, content in attachments:
        maintype, subtype = mime.split("/")
        message.add_attachment(content, maintype=maintype, subtype=subtype, filename=file_name)
    message.set_boundary(f"=={message_id}==")
    return message.as_bytes(policy=SMTP)


def broken_pdf() -> bytes:
    """先頭は PDF だが、途中で切れていて開けない（EVAL-07）。"""
    return text_pdf([["Item 1 Line Pipe API 5L X52 168.3 x 7.11"]])[:300]


# ---------------------------------------------------------------- 正解の行


Line = dict[str, Any]


def line(no: int, source: list[str], expect: dict[str, Any] | None = None, **values: Any) -> Line:
    row: Line = {"no": no}
    for field in FIELDS:
        row[field] = values.get(field)
    row["source"] = source
    if expect:
        row["expect"] = expect
    return row


def write_case(
    root: Path,
    sample: str,
    title: str,
    features: list[str],
    documents: dict[str, bytes],
    lines: list[Line],
) -> None:
    directory = root / "samples" / sample
    directory.mkdir(parents=True, exist_ok=True)
    for name, content in documents.items():
        (directory / name).write_bytes(content)
    expected = {
        "sample": sample,
        "title": title,
        "features": features,
        "documents": sorted(documents),
        "lines": lines,
    }
    (directory / "expected.json").write_text(
        json.dumps(expected, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )


def item_sheet(title: str, rows: list[Row]) -> list[Row]:
    """Item List のシート。1〜3 行目は表題、4 行目が見出し、5 行目から品目。"""
    return [
        ["REQUEST FOR QUOTATION - ITEM LIST"],
        [title],
        ["All dimensions in mm unless otherwise noted"],
        HEADER,
        *rows,
    ]


def cells(sheet_file: str, sheet: str, n: int) -> str:
    """n 行目の品目の引用元（シート名とセル番地）。品目は 5 行目から。"""
    return f"{sheet_file} {sheet}!A{n + 4}:L{n + 4}"


# ---------------------------------------------------------------- サンプル 1: .xlsx だけ


def sample_01(root: Path) -> None:
    book, sheet = "ItemList_K-Plant_Piping.xlsx", "Item List"
    rows = [
        [1, "Line Pipe", "API 5L", "X52", 168.3, 7.11, 12000, "BE", 120, "本", "2027/02/15"],
        [2, "Line Pipe", "API 5L", "X52", 219.1, 8.18, "DRL", "BE", 860, "m", "2027/02/15"],
        [3, "Seamless Pipe", "ASTM A106", "B", 114.3, 6.02, "SRL", "BE", 45, "本", "2027/03/01"],
        [4, "Seamless Pipe", "ASTM A106", "B", 60.3, 3.91, 6000, "PE", 30, "本", "2027/03/01"],
        [5, "ERW Pipe", "ASTM A53", "B", 88.9, 5.49, 6000, "PE", 2.5, "t", "2027/03/01", "Galv."],
        [6, "CS Pipe", "JIS G3454", "STPG370", 114.3, 6.0, 5500, "PE", 20, "本", "2027/03/15"],
    ]
    lines = [
        line(
            1,
            [cells(book, sheet, 1)],
            desc="Line Pipe",
            std="API 5L",
            grade="X52",
            od="168.3",
            wt="7.11",
            len="12000",
            end="BE",
            qty="120",
            unit="本",
            deliv="2027-02-15",
        ),
        line(
            2,
            [cells(book, sheet, 2)],
            desc="Line Pipe",
            std="API 5L",
            grade="X52",
            od="219.1",
            wt="8.18",
            len="DRL",
            end="BE",
            qty="860",
            unit="m",
            deliv="2027-02-15",
        ),
        line(
            3,
            [cells(book, sheet, 3)],
            desc="Seamless Pipe",
            std="ASTM A106",
            grade="B",
            od="114.3",
            wt="6.02",
            len="SRL",
            end="BE",
            qty="45",
            unit="本",
            deliv="2027-03-01",
        ),
        line(
            4,
            [cells(book, sheet, 4)],
            desc="Seamless Pipe",
            std="ASTM A106",
            grade="B",
            od="60.3",
            wt="3.91",
            len="6000",
            end="PE",
            qty="30",
            unit="本",
            deliv="2027-03-01",
        ),
        line(
            5,
            [cells(book, sheet, 5)],
            desc="ERW Pipe",
            std="ASTM A53",
            grade="B",
            od="88.9",
            wt="5.49",
            len="6000",
            end="PE",
            qty="2.5",
            unit="t",
            deliv="2027-03-01",
            rem="Galv.",
        ),
        line(
            6,
            [cells(book, sheet, 6)],
            desc="CS Pipe",
            std="JIS G3454",
            grade="STPG370",
            od="114.3",
            wt="6",
            len="5500",
            end="PE",
            qty="20",
            unit="本",
            deliv="2027-03-15",
        ),
    ]
    write_case(
        root,
        "01",
        "EPC-K 社 プラント配管（.xlsx だけ）",
        ["xlsx_only"],
        {book: xlsx({sheet: item_sheet("Project: K-Plant Piping (fictitious)", rows)})},
        lines,
    )


# ---------------------------------------------------------------- サンプル 2: 文字を持つ PDF


def sample_02(root: Path) -> None:
    name = "RFQ_L-Pipeline_Spec.pdf"
    page1: Page = [
        "REQUEST FOR QUOTATION  RFQ-L-2026-118 (fictitious)",
        "Project: L-Pipeline Extension   Customer: EPC-L Corporation",
        "",
        "1. Scope: Supply of carbon steel line pipe and seamless pipe as listed below.",
        "",
        PDF_HEADER,
        [
            1,
            "Line Pipe",
            "API 5L",
            "X42",
            323.9,
            9.53,
            12000,
            "BE",
            "50 本",
            "12 weeks ARO",
            "NACE",
        ],
        [2, "Line Pipe", "API 5L", "X42", 273.1, 9.27, 12000, "BE", "40 本", "12 weeks ARO"],
        [3, "Seamless Pipe", "ASTM A106", "B", 168.3, 10.97, "SRL", "BE", "24 本", "20 Jan 2027"],
        [4, "Seamless Pipe", "ASTM A106", "C", 114.3, 8.56, "DRL", "BE", "300 m", "20 Jan 2027"],
    ]
    page2: Page = [
        "RFQ-L-2026-118  (continued)",
        "",
        PDF_HEADER,
        [5, "ERW Pipe", "ASTM A53", "A", 60.3, 5.54, 6000, "PE", "1.2 t", "12 weeks ARO"],
        "",
        "2. Inspection: EN 10204 3.1 certificate required.",
        "3. Packing: Bundled, with end caps.",
    ]
    lines = [
        line(
            1,
            [f"{name} p.1"],
            desc="Line Pipe",
            std="API 5L",
            grade="X42",
            od="323.9",
            wt="9.53",
            len="12000",
            end="BE",
            qty="50",
            unit="本",
            deliv="ARO 12 weeks",
            rem="NACE",
        ),
        line(
            2,
            [f"{name} p.1"],
            desc="Line Pipe",
            std="API 5L",
            grade="X42",
            od="273.1",
            wt="9.27",
            len="12000",
            end="BE",
            qty="40",
            unit="本",
            deliv="ARO 12 weeks",
        ),
        line(
            3,
            [f"{name} p.1"],
            desc="Seamless Pipe",
            std="ASTM A106",
            grade="B",
            od="168.3",
            wt="10.97",
            len="SRL",
            end="BE",
            qty="24",
            unit="本",
            deliv="2027-01-20",
        ),
        line(
            4,
            [f"{name} p.1"],
            desc="Seamless Pipe",
            std="ASTM A106",
            grade="C",
            od="114.3",
            wt="8.56",
            len="DRL",
            end="BE",
            qty="300",
            unit="m",
            deliv="2027-01-20",
        ),
        line(
            5,
            [f"{name} p.2"],
            desc="ERW Pipe",
            std="ASTM A53",
            grade="A",
            od="60.3",
            wt="5.54",
            len="6000",
            end="PE",
            qty="1.2",
            unit="t",
            deliv="ARO 12 weeks",
        ),
    ]
    write_case(
        root,
        "02",
        "EPC-L 社 パイプライン延伸（文字の PDF）",
        ["text_pdf"],
        {name: text_pdf([page1, page2])},
        lines,
    )


# ---------------------------------------------------------------- サンプル 3: スキャン PDF


def sample_03(root: Path) -> None:
    name = "RFQ_M-Scan.pdf"
    page: Page = [
        "REQUEST FOR QUOTATION  M-2026-077 (fictitious)",
        "Customer: EPC-M Co., Ltd.   Project: M-Works Piping Renewal",
        "",
        PDF_HEADER,
        [1, "STPG Pipe", "JIS G3454", "STPG370", 60.5, 3.9, 5500, "PE", "240 m", "2027-02-01"],
        [2, "STPG Pipe", "JIS G3454", "STPG410", 89.1, 5.5, 5500, "PE", "150 m", "2027-02-01"],
        [3, "STPG Pipe", "JIS G3454", "STPG370", 114.3, 6.0, 5500, "PE", "108 m", "2027-02-01"],
        [4, "STPG Pipe", "JIS G3454", "STPG370", 165.2, 7.1, 5500, "BE", "72 m", "2027-02-15"],
    ]
    faded = (5, 4)  # 2 行目の外径（89.1）がかすれて読めない
    source = [f"{name} p.1"]
    lines = [
        line(
            1,
            source,
            desc="STPG Pipe",
            std="JIS G3454",
            grade="STPG370",
            od="60.5",
            wt="3.9",
            len="5500",
            end="PE",
            qty="240",
            unit="m",
            deliv="2027-02-01",
        ),
        line(
            2,
            source,
            {
                "od": {
                    "judge": "warn",
                    "rule": "unreadable",
                    "reason": "原本の該当箇所が判読できません",
                }
            },
            desc="STPG Pipe",
            std="JIS G3454",
            grade="STPG410",
            od=None,
            wt="5.5",
            len="5500",
            end="PE",
            qty="150",
            unit="m",
            deliv="2027-02-01",
        ),
        line(
            3,
            source,
            desc="STPG Pipe",
            std="JIS G3454",
            grade="STPG370",
            od="114.3",
            wt="6",
            len="5500",
            end="PE",
            qty="108",
            unit="m",
            deliv="2027-02-01",
        ),
        line(
            4,
            source,
            desc="STPG Pipe",
            std="JIS G3454",
            grade="STPG370",
            od="165.2",
            wt="7.1",
            len="5500",
            end="BE",
            qty="72",
            unit="m",
            deliv="2027-02-15",
        ),
    ]
    write_case(
        root,
        "03",
        "EPC-M 社 配管更新（スキャン PDF・かすれ 1 箇所）",
        ["scanned_pdf", "faded_od"],
        {name: scanned_pdf(page, faded)},
        lines,
    )


# ---------------------------------------------------------------- サンプル 4: 添付つきの .eml


def sample_04(root: Path) -> None:
    mail, book, sheet = "RFQ_N-GasPlant.eml", "ItemList_N.xlsx", "Item List"
    rows = [
        [1, "Line Pipe", "API 5L", "B", 114.3, 6.02, 12000, "BE", 80, "本"],
        [2, "Line Pipe", "API 5L", "B", 168.3, 7.11, 12000, "BE", 64, "本"],
        [3, "Line Pipe", "API 5L", "X60", 219.1, 8.18, "DRL", "BE", 1200, "m"],
        [4, "Seamless Pipe", "ASTM A106", "B", 60.3, 3.91, "SRL", "PE", 36, "本", None, "Pickled"],
    ]
    body = (
        "パイプメーカー株式会社\n営業部 御中\n\n"
        "いつもお世話になっております。EPC-N 社 調達部です（架空）。\n"
        "N 社ガスプラント向け配管材について、添付の Item List の品目でお見積りをお願いします。\n"
        "納期は受注後 10 週でお願いします。\n"
        "図面の注記は添付の Word ファイルをご参照ください。\n\n"
        "以上、よろしくお願いいたします。\n"
    )
    deliv = f"{mail} 本文「納期は受注後 10 週でお願いします。」"

    def cited(n: int) -> list[str]:
        return [f"{mail} 添付 {cells(book, sheet, n)}", deliv]

    lines = [
        line(
            1,
            cited(1),
            desc="Line Pipe",
            std="API 5L",
            grade="B",
            od="114.3",
            wt="6.02",
            len="12000",
            end="BE",
            qty="80",
            unit="本",
            deliv="ARO 10 weeks",
        ),
        line(
            2,
            cited(2),
            desc="Line Pipe",
            std="API 5L",
            grade="B",
            od="168.3",
            wt="7.11",
            len="12000",
            end="BE",
            qty="64",
            unit="本",
            deliv="ARO 10 weeks",
        ),
        line(
            3,
            cited(3),
            desc="Line Pipe",
            std="API 5L",
            grade="X60",
            od="219.1",
            wt="8.18",
            len="DRL",
            end="BE",
            qty="1200",
            unit="m",
            deliv="ARO 10 weeks",
        ),
        line(
            4,
            cited(4),
            desc="Seamless Pipe",
            std="ASTM A106",
            grade="B",
            od="60.3",
            wt="3.91",
            len="SRL",
            end="PE",
            qty="36",
            unit="本",
            deliv="ARO 10 weeks",
            rem="Pickled",
        ),
    ]
    attachments = [
        (
            book,
            "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            xlsx({sheet: item_sheet("Project: N Gas Plant (fictitious)", rows)}),
        ),
        (
            "Drawing_Notes.docx",
            "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            docx_bytes("All pipes shall be supplied with plastic end caps."),
        ),
    ]
    write_case(
        root,
        "04",
        "EPC-N 社 ガスプラント（添付つき .eml）",
        ["eml", "attachment_xlsx", "attachment_unsupported"],
        {mail: eml_bytes("【見積依頼】N 社ガスプラント向け配管材", body, attachments, "sample04")},
        lines,
    )


# ---------------------------------------------------------------- サンプル 5: 混在


def sample_05(root: Path) -> None:
    book, sheet, spec = "ItemList_P-Refinery.xlsx", "Item List", "TechSpec_P-Refinery.pdf"
    rows = [
        [1, "Line Pipe", "API 5L", "X52", '4.5"', '0.237"', 12000, "BE", 60, "本", "2027/04/10"],
        [2, "Line Pipe", "API 5L", "X52", '3.5"', '0.216"', "5-7m", "PE", 30, "本", "2027/04/10"],
        [3, "Seamless Pipe", "ASTM A106", "B", 168.3, 7.11, 12000, "BE", 40, "本", "2027/04/10"],
        [4, "Seamless Pipe", "ASTM A106", "X52", 114.3, 6.02, "SRL", "BE", 20, "本", "2027/04/10"],
        [5, "ERW Pipe", "ASTM A53", "B", 60.3, 3.91, 6000, "PE", 1.8, "t", None],
        [6, "Line Pipe", "API 5L", "X42", 8.18, 219.1, 12000, "BE", 16, "本", "2027/04/10"],
    ]
    page: Page = [
        "TECHNICAL SPECIFICATION  TS-P-2026-031 (fictitious)",
        "Project: P-Refinery Revamp   Customer: EPC-P Engineering",
        "",
        "1. Seamless pipe for process lines",
        "   Seamless Pipe ASTM A106 Gr. B, OD 168.3 mm x WT 7.11 mm, 12000 mm, BE, Qty 42 本",
        "",
        "2. General: Hydrostatic test per the applicable standard.",
    ]
    lines = [
        line(
            1,
            [cells(book, sheet, 1)],
            {"od": {"original": '4.5"'}, "wt": {"original": '0.237"'}},
            desc="Line Pipe",
            std="API 5L",
            grade="X52",
            od="114.3",
            wt="6.02",
            len="12000",
            end="BE",
            qty="60",
            unit="本",
            deliv="2027-04-10",
        ),
        line(
            2,
            [cells(book, sheet, 2)],
            {
                "od": {"original": '3.5"'},
                "wt": {"original": '0.216"'},
                "len": {
                    "judge": "check",
                    "rule": "length_unparsed",
                    "reason": "長さの表記を換算できません",
                },
            },
            desc="Line Pipe",
            std="API 5L",
            grade="X52",
            od="88.9",
            wt="5.49",
            len="5-7m",
            end="PE",
            qty="30",
            unit="本",
            deliv="2027-04-10",
        ),
        line(
            3,
            [cells(book, sheet, 3), f"{spec} p.1"],
            {
                "qty": {
                    "judge": "warn",
                    "rule": "d",
                    "candidates": [
                        {"value": "40", "source": cells(book, sheet, 3)},
                        {"value": "42", "source": f"{spec} p.1"},
                    ],
                }
            },
            desc="Seamless Pipe",
            std="ASTM A106",
            grade="B",
            od="168.3",
            wt="7.11",
            len="12000",
            end="BE",
            qty=None,
            unit="本",
            deliv="2027-04-10",
        ),
        line(
            4,
            [cells(book, sheet, 4)],
            {"grade": {"judge": "warn", "rule": "c"}},
            desc="Seamless Pipe",
            std="ASTM A106",
            grade="X52",
            od="114.3",
            wt="6.02",
            len="SRL",
            end="BE",
            qty="20",
            unit="本",
            deliv="2027-04-10",
        ),
        line(
            5,
            [cells(book, sheet, 5)],
            {"deliv": {"judge": "warn", "rule": "a"}},
            desc="ERW Pipe",
            std="ASTM A53",
            grade="B",
            od="60.3",
            wt="3.91",
            len="6000",
            end="PE",
            qty="1.8",
            unit="t",
            deliv=None,
        ),
        line(
            6,
            [cells(book, sheet, 6)],
            {"od": {"judge": "warn", "rule": "b"}, "wt": {"judge": "warn", "rule": "b"}},
            desc="Line Pipe",
            std="API 5L",
            grade="X42",
            od="8.18",
            wt="219.1",
            len="12000",
            end="BE",
            qty="16",
            unit="本",
            deliv="2027-04-10",
        ),
    ]
    write_case(
        root,
        "05",
        "EPC-P 社 製油所改修（混在）",
        ["inch", "qty_conflict", "grade_mismatch", "od_wt_swapped", "no_delivery"],
        {
            book: xlsx({sheet: item_sheet("Project: P-Refinery Revamp (fictitious)", rows)}),
            spec: text_pdf([page]),
        },
        lines,
    )


# ---------------------------------------------------------------- 特殊な書類


def many_rows(count: int) -> bytes:
    rows = [
        [n, "Line Pipe", "API 5L", "X52", 168.3, 7.11, 12000, "BE", 10 + n % 7, "本", "2027/05/01"]
        for n in range(1, count + 1)
    ]
    return xlsx({"Item List": item_sheet(f"{count} rows (fictitious)", rows)})


def special(root: Path) -> None:
    directory = root / "special"
    directory.mkdir(parents=True, exist_ok=True)
    cover: Page = [
        "COVER LETTER (fictitious)",
        "",
        "Dear Sales Team,",
        "We will send the item list for the Q-Project next week.",
        "This letter contains no line items.",
        "Best regards, EPC-Q Procurement",
    ]
    files = {
        "broken.pdf": broken_pdf(),
        "no_items.pdf": text_pdf([cover]),
        "rows_200.xlsx": many_rows(200),
        "rows_201.xlsx": many_rows(201),
    }
    for name, content in files.items():
        (directory / name).write_bytes(content)


def generate(root: Path = FIXTURES_DIR) -> None:
    sample_01(root)
    sample_02(root)
    sample_03(root)
    sample_04(root)
    sample_05(root)
    special(root)


if __name__ == "__main__":
    generate(Path(sys.argv[1]) if len(sys.argv) > 1 else FIXTURES_DIR)

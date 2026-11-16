"""確定版 Excel の Item List（R-13-1, R-13-2, R-13-5、API-23）。"""

import io
from typing import Any

from openpyxl import Workbook

HEADERS = [  # 07-api-ipo.md API-23 の見出し行（R-05-1 の 13 列）
    "No",
    "Description",
    "Standard",
    "Grade",
    "OD",
    "WT",
    "Length",
    "End Condition",
    "Qty",
    "Unit",
    "Delivery",
    "Remarks",
    "Source Reference",
]
SHEET_TITLE = "Item List"
MANUAL_SOURCE = "手入力"  # R-13-5、ADR-003


def source_reference(citations: list[tuple[int, int, str]], manual: bool) -> str:
    """引用元列（R-13-5）。citations は (項目の並び, 引用元の順, 「ファイル名 位置」)。

    項目の並び → 引用元の順に並べ、重複を除いて「; 」でつなぐ。手で追加した行は「手入力」。
    """
    if manual:
        return MANUAL_SOURCE
    return "; ".join(dict.fromkeys(text for _, _, text in sorted(citations)))


def build_workbook(rows: list[list[Any]]) -> bytes:
    """1 シート・13 列。判定は入れない（R-13-1）。rows は T-15.snapshot_data の rows。"""
    workbook = Workbook()
    sheet = workbook.worksheets[0]
    sheet.title = SHEET_TITLE
    sheet.append(HEADERS)
    for row in rows:
        sheet.append(row)
    buffer = io.BytesIO()
    workbook.save(buffer)
    return buffer.getvalue()


def excel_file_name(case_name: str, version_no: int) -> str:
    """R-13-2。"""
    return f"{case_name}_ItemList_v{version_no}.xlsx"

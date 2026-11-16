"""確定版 Excel（R-13-1, R-13-2, R-13-5、API-23）。TC-133 と、Excel の形。"""

import io

from openpyxl import load_workbook

from app.domain.item_list_excel import (
    HEADERS,
    build_workbook,
    excel_file_name,
    source_reference,
)


def test_tc133_a_line_read_from_three_documents_joins_them_without_duplicates() -> None:
    citations = [  # (項目の並び, 引用元の順, 「ファイル名 位置」)
        (3, 0, "C.pdf p.3"),
        (0, 0, "A.xlsx Sheet1!B5"),
        (1, 0, "A.xlsx Sheet1!B5"),
        (9, 0, "B.eml 本文 14 行目"),
        (0, 1, "B.eml 本文 14 行目"),
    ]

    assert source_reference(citations, manual=False) == (
        "A.xlsx Sheet1!B5; B.eml 本文 14 行目; C.pdf p.3"
    )


def test_tc133_a_manually_added_line_is_manual_input() -> None:
    assert source_reference([], manual=True) == "手入力"


def test_r13_1_the_workbook_has_one_sheet_with_13_columns_and_no_judgements() -> None:
    rows = [
        [
            1,
            "Line Pipe",
            "API 5L",
            "X52",
            "168.30",
            "7.11",
            "12000",
            "BE",
            "120",
            "本",
            "2027-02-15",
            None,
            "A.xlsx Sheet1!B5",
        ],
        [2, None, None, None, None, None, None, None, None, None, None, None, "手入力"],
    ]

    workbook = load_workbook(io.BytesIO(build_workbook(rows)))

    assert len(workbook.worksheets) == 1
    sheet = workbook.worksheets[0]
    values = [list(row) for row in sheet.iter_rows(values_only=True)]
    assert values[0] == HEADERS
    assert HEADERS == [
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
    assert values[1:] == rows
    assert sheet.max_column == 13


def test_r13_2_the_file_name_is_case_name_item_list_and_version() -> None:
    assert excel_file_name("EPC-A 社 配管", 2) == "EPC-A 社 配管_ItemList_v2.xlsx"

"""TOOL-02 .xlsx を読む、TOOL-03 PDF のページのテキスト、TOOL-04 PDF のページ画像（03-agent.md）。

どれも原本を読むだけで、何も書かない（GR-03）。
"""

import io
from datetime import date, datetime
from typing import Any

from openpyxl import load_workbook
from openpyxl.utils.cell import range_boundaries

from app.agent.tools.context import RunContext, ToolError, load_document
from app.pdf import page_image_png, page_texts

MAX_TEXT_PAGES = 10  # TOOL-03 は 1 回 10 ページまで
MAX_IMAGE_SIDE = 2000  # TOOL-04 は長辺 2000px まで


def _cell_text(value: Any) -> str:
    if isinstance(value, datetime):
        return (
            value.date().isoformat() if value.time() == datetime.min.time() else value.isoformat()
        )
    if isinstance(value, date):
        return value.isoformat()
    return str(value)


def read_xlsx(
    ctx: RunContext, doc_id: str, sheet: str | None, cell_range: str | None
) -> dict[str, Any]:
    """値の入ったセルだけを、シート名とセル番地つきで返す。range は sheet と一緒に指定する。"""
    document, content = load_document(ctx, doc_id, "xlsx")
    try:
        workbook = load_workbook(io.BytesIO(content), read_only=True, data_only=True)
    except Exception:  # openpyxl は壊れ方に応じていろいろな例外を出す
        raise ToolError("FILE_UNREADABLE", document.file_name) from None
    try:
        names = list(workbook.sheetnames)
        if sheet is not None and sheet not in names:
            raise ToolError(
                "INVALID_ARGUMENT", f"シート {sheet} はありません（{', '.join(names)}）"
            )
        bounds: dict[str, Any] = {}
        if cell_range is not None:
            if sheet is None:
                raise ToolError(
                    "INVALID_ARGUMENT", "range を指定するときは sheet も指定してください"
                )
            try:
                min_col, min_row, max_col, max_row = range_boundaries(cell_range)
            except ValueError:
                raise ToolError("INVALID_ARGUMENT", f"範囲 {cell_range} を読めません") from None
            bounds = {
                "min_col": min_col,
                "min_row": min_row,
                "max_col": max_col,
                "max_row": max_row,
            }
        cells = []
        for name in [sheet] if sheet is not None else names:
            for row in workbook[name].iter_rows(**bounds):
                for cell in row:
                    value = getattr(cell, "value", None)
                    if value is None or (isinstance(value, str) and not value.strip()):
                        continue
                    cells.append(
                        {"sheet": name, "address": cell.coordinate, "value": _cell_text(value)}
                    )
        return {"sheets": names, "cells": cells}
    finally:
        workbook.close()


def read_pdf_text(
    ctx: RunContext, doc_id: str, page_from: int, page_to: int
) -> list[dict[str, Any]]:
    """ページ番号は 1 から。char_count は空白を除いた文字数（スキャンのページは 0）。"""
    document, content = load_document(ctx, doc_id, "pdf")
    if page_from < 1 or page_to < page_from or page_to - page_from + 1 > MAX_TEXT_PAGES:
        raise ToolError("INVALID_ARGUMENT", "ページは 1 から、1 回 10 ページまで指定してください")
    texts = page_texts(content, page_from, page_to)
    if texts is None:
        raise ToolError("FILE_UNREADABLE", document.file_name)
    if not texts:
        raise ToolError("INVALID_ARGUMENT", "ページ番号が書類のページ数を超えています")
    return [
        {"page": page_from + i, "text": text, "char_count": len("".join(text.split()))}
        for i, text in enumerate(texts)
    ]


def read_pdf_page_image(ctx: RunContext, doc_id: str, page: int) -> dict[str, Any]:
    document, content = load_document(ctx, doc_id, "pdf")
    if page < 1:
        raise ToolError("INVALID_ARGUMENT", "ページは 1 から指定してください")
    try:
        image = page_image_png(content, page, MAX_IMAGE_SIDE)
    except IndexError:
        raise ToolError("INVALID_ARGUMENT", "ページ番号が書類のページ数を超えています") from None
    if image is None:
        raise ToolError("FILE_UNREADABLE", document.file_name)
    return {"page": page, "image": image}

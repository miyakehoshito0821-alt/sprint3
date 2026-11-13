"""pypdfium2 を呼ぶ唯一の場所（型の付いた出入口）。

pypdfium2 は型の情報を持たないので、mypy の設定でこのモジュールだけ型なしの呼び出しを許している。
"""

import pypdfium2 as pdfium


def page_count(content: bytes) -> int | None:
    """開けない PDF は None。"""
    try:
        document = pdfium.PdfDocument(content)
    except pdfium.PdfiumError:
        return None
    try:
        count = len(document)
    finally:
        document.close()
    return count or None

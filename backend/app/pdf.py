"""pypdfium2 を呼ぶ唯一の場所（型の付いた出入口）。

pypdfium2 は型の情報を持たないので、mypy の設定でこのモジュールだけ型なしの呼び出しを許している。
"""

import io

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


def is_scanned(content: bytes) -> bool:
    """どのページにも文字が無ければスキャンとみなす（ADR-007）。開けない PDF は False。"""
    try:
        document = pdfium.PdfDocument(content)
    except pdfium.PdfiumError:
        return False
    try:
        if len(document) == 0:
            return False
        for index in range(len(document)):
            page = document[index]
            textpage = page.get_textpage()
            try:
                if textpage.get_text_range().strip():
                    return False
            finally:
                textpage.close()
                page.close()
        return True
    finally:
        document.close()


def page_texts(content: bytes, page_from: int, page_to: int) -> list[str] | None:
    """page_from〜page_to（1 から、両端を含む）のテキスト。開けない PDF は None。

    page_to が最後のページを超えたら最後のページまでに切り詰める（ADR-009）。
    page_from が最後のページを超えたときは空のリスト。
    """
    try:
        document = pdfium.PdfDocument(content)
    except pdfium.PdfiumError:
        return None
    try:
        if page_from > len(document):
            return []
        texts: list[str] = []
        for index in range(page_from - 1, min(page_to, len(document))):
            page = document[index]
            textpage = page.get_textpage()
            try:
                texts.append(str(textpage.get_text_range()))
            finally:
                textpage.close()
                page.close()
        return texts
    finally:
        document.close()


def page_image_png(content: bytes, page_no: int, max_side: int) -> bytes | None:
    """1 ページを、長辺が max_side px になるよう描いた PNG。開けない PDF は None。

    書類のページ数を超えたページは IndexError。
    """
    try:
        document = pdfium.PdfDocument(content)
    except pdfium.PdfiumError:
        return None
    try:
        if page_no > len(document):
            raise IndexError(page_no)
        page = document[page_no - 1]
        try:
            width, height = page.get_size()
            bitmap = page.render(scale=max_side / max(width, height))
            image = bitmap.to_pil()
        finally:
            page.close()
        buffer = io.BytesIO()
        image.save(buffer, format="PNG")
        return buffer.getvalue()
    finally:
        document.close()

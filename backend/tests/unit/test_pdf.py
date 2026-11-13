"""app/pdf.py: ページ数とスキャンの判定（ADR-007）。"""

from app.pdf import is_scanned, page_count
from tests.helpers.files import pdf_bytes


def test_page_count_of_a_readable_and_a_broken_pdf() -> None:
    assert page_count(pdf_bytes(3)) == 3
    assert page_count(b"%PDF-1.4\nbroken") is None


def test_a_pdf_without_any_text_is_scanned() -> None:
    assert is_scanned(pdf_bytes(2)) is True


def test_a_pdf_with_text_is_not_scanned() -> None:
    assert is_scanned(pdf_bytes(2, text="API 5L X52")) is False


def test_a_broken_pdf_is_not_scanned() -> None:
    assert is_scanned(b"%PDF-1.4\nbroken") is False

"""書類の形式とサイズ（R-03-1〜R-03-4）。"""

import io
import re
import zipfile

from app.pdf import is_scanned, page_count

MAX_FILE_BYTES = 20 * 1024 * 1024  # R-03-3
MAX_FILES_PER_CASE = 20  # R-03-4
EXTENSIONS = {".xlsx": "xlsx", ".pdf": "pdf", ".eml": "eml"}  # R-03-1

_HEADER_LINE = re.compile(rb"^[!-9;-~]+:[ \t]?.*$")
_MAIL_HEADERS = {b"from", b"to", b"subject", b"date", b"mime-version", b"received", b"message-id"}


def kind_of(file_name: str, content: bytes) -> str | None:
    """拡張子と中身の両方が合えば形式を返す。合わなければ None（R-03-2）。"""
    extension = file_name[file_name.rfind(".") :].lower() if "." in file_name else ""
    kind = EXTENSIONS.get(extension)
    if kind == "pdf" and content.startswith(b"%PDF-"):
        return kind
    if kind == "xlsx" and _is_xlsx(content):
        return kind
    if kind == "eml" and _looks_like_mail(content):
        return kind
    return None


def _is_xlsx(content: bytes) -> bool:
    if not content.startswith(b"PK\x03\x04"):
        return False
    try:
        with zipfile.ZipFile(io.BytesIO(content)) as archive:
            names = archive.namelist()
    except zipfile.BadZipFile:
        return False
    return "[Content_Types].xml" in names and any(n.startswith("xl/") for n in names)


def _looks_like_mail(content: bytes) -> bool:
    head = content[:8192].split(b"\r\n\r\n", 1)[0].split(b"\n\n", 1)[0]
    lines = [line.rstrip(b"\r") for line in head.split(b"\n") if line.strip()]
    if not lines or not _HEADER_LINE.match(lines[0]):
        return False
    names = {line.split(b":", 1)[0].lower() for line in lines if _HEADER_LINE.match(line)}
    return bool(names & _MAIL_HEADERS)


def pdf_page_count(content: bytes) -> int | None:
    """開けない PDF は None（受け付けはする。実行のときに FILE_UNREADABLE になる。EVAL-07）。"""
    return page_count(content)


def pdf_is_scanned(content: bytes) -> bool:
    """どのページにも文字が無い PDF（ADR-007）。"""
    return is_scanned(content)

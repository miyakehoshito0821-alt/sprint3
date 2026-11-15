"""TOOL-05 .eml を展開する（03-agent.md、R-03-5）。

本文を行番号つきで返し、添付を書類（T-04）とその実行の読込状態（T-08）に足す。
R-03-1 の形式（.xlsx / .pdf / .eml）の添付は未読込、それ以外は「スキップ」にする。
2 回目以降は、すでに足した添付をそのまま返す。
"""

import email
import email.policy
import hashlib
import re
import uuid
from datetime import UTC, datetime
from email.message import EmailMessage
from html import unescape
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.agent.tools.context import (
    RunContext,
    ToolError,
    document_in_run,
    read_original,
    unreadable,
)
from app.db.models import Document, RunDocument
from app.domain.documents import kind_of, pdf_is_scanned, pdf_page_count
from app.storage.documents import document_path, save_document

SKIP_REASON = "対応しない形式の添付"
_TAG = re.compile(r"<[^>]+>")


def _body_text(message: EmailMessage) -> str:
    part = message.get_body(("plain", "html"))
    if part is None:
        return ""
    text = str(part.get_content())
    if part.get_content_type() == "text/html":
        text = unescape(_TAG.sub("", text))
    return text


def _attachment_view(document: Document) -> dict[str, Any]:
    return {
        "doc_id": str(document.id),
        "file_name": document.file_name,
        "kind": document.kind,
        "supported": document.kind != "attachment_unsupported",
    }


def _add_attachments(
    session: Session, ctx: RunContext, parent: Document, message: EmailMessage
) -> list[Document]:
    added = []
    for number, part in enumerate(message.iter_attachments(), start=1):
        name = part.get_filename() or f"attachment-{number}"
        content = part.get_payload(decode=True)
        if not isinstance(content, bytes) or not content:
            continue
        kind = kind_of(name, content) or "attachment_unsupported"
        document_id = uuid.uuid4()
        extension = name[name.rfind(".") :].lower() if "." in name else ""
        path = document_path(ctx.document_root, ctx.case_id, document_id, extension)
        save_document(path, content)
        document = Document(
            id=document_id,
            case_id=ctx.case_id,
            parent_document_id=parent.id,
            file_name=name,
            kind=kind,
            size_bytes=len(content),
            sha256=hashlib.sha256(content).hexdigest(),
            storage_path=str(path),
            page_count=pdf_page_count(content) if kind == "pdf" else None,
            is_scanned=pdf_is_scanned(content) if kind == "pdf" else False,
            uploaded_by=None,
            created_at=datetime.now(UTC),
        )
        session.add(document)
        session.flush()
        skipped = kind == "attachment_unsupported"
        session.add(
            RunDocument(
                run_id=ctx.run_id,
                document_id=document_id,
                status="スキップ" if skipped else "未読込",
                skip_reason=SKIP_REASON if skipped else None,
            )
        )
        added.append(document)
    return added


def _parse(parent: Document) -> EmailMessage:
    if parent.kind != "eml":
        raise ToolError("INVALID_ARGUMENT", f"{parent.file_name} は eml ではありません")
    try:
        message = email.message_from_bytes(read_original(parent), policy=email.policy.default)
    except Exception:  # 標準の email は壊れたメールでも例外を出さずに読むことが多い
        raise unreadable(parent) from None
    if not isinstance(message, EmailMessage):
        raise unreadable(parent)
    return message


def _lines(message: EmailMessage) -> list[dict[str, Any]]:
    lines = _body_text(message).splitlines()
    return [{"line": n, "text": text} for n, text in enumerate(lines, start=1)]


def body_lines(ctx: RunContext, doc_id: str) -> list[dict[str, Any]]:
    """.eml の本文を行番号つきで返す。何も書かない（抽出サブエージェントへの入力。ADR-009）。"""
    with Session(ctx.engine) as session:
        parent = document_in_run(session, ctx, doc_id)
        session.expunge(parent)
    return _lines(_parse(parent))


def expand_eml(ctx: RunContext, doc_id: str) -> dict[str, Any]:
    """.eml 自身の読込状態は変えない（未読込のまま。本文は TOOL-13 で抽出する。ADR-009）。"""
    with Session(ctx.engine) as session, session.begin():
        parent = document_in_run(session, ctx, doc_id)
        message = _parse(parent)
        attachments = list(
            session.scalars(
                select(Document)
                .where(Document.parent_document_id == parent.id)
                .order_by(Document.created_at)
            )
        )
        if not attachments:
            attachments = _add_attachments(session, ctx, parent, message)
        return {
            "subject": str(message.get("Subject", "")),
            "from": str(message.get("From", "")),
            "date": str(message.get("Date", "")),
            "body_lines": _lines(message),
            "attachments": [_attachment_view(document) for document in attachments],
        }

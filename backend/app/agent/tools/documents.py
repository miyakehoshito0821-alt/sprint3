"""TOOL-01 書類の一覧（03-agent.md）。その実行の T-08 に載った書類だけを返す（GR-02）。"""

import io
from pathlib import Path
from typing import Any

from openpyxl import load_workbook
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.agent.tools.context import RunContext
from app.db.models import Document, RunDocument


def _sheet_names(path: str) -> list[str] | None:
    try:
        with Path(path).open("rb") as stream:
            workbook = load_workbook(io.BytesIO(stream.read()), read_only=True)
    except Exception:  # 開けない .xlsx は、読むとき（TOOL-02）に FILE_UNREADABLE になる
        return None
    names = list(workbook.sheetnames)
    workbook.close()
    return names


def list_documents(ctx: RunContext) -> list[dict[str, Any]]:
    with Session(ctx.engine) as session:
        rows = session.execute(
            select(Document, RunDocument.status)
            .join(RunDocument, RunDocument.document_id == Document.id)
            .where(RunDocument.run_id == ctx.run_id, Document.case_id == ctx.case_id)
            .order_by(Document.created_at, Document.file_name)
        ).all()
    return [
        {
            "doc_id": str(document.id),
            "file_name": document.file_name,
            "kind": document.kind,
            "parent_doc_id": str(document.parent_document_id)
            if document.parent_document_id
            else None,
            "pages": document.page_count,
            "sheets": _sheet_names(document.storage_path) if document.kind == "xlsx" else None,
            "status": status,
        }
        for document, status in rows
    ]

"""F-03 書類の追加と外す（API-09, API-10）。"""

import hashlib
import uuid
from datetime import UTC, datetime
from pathlib import Path
from typing import Annotated, Any

from fastapi import APIRouter, File, Form, Query, Request, UploadFile
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.cases import CaseSummary, load_case_for_update, summarize
from app.api.deps import AuthUser, Db
from app.api.errors import ApiError
from app.config import resolve_from_root
from app.db.history import record_case_history
from app.db.models import Case, Document, Run, RunDocument
from app.domain.documents import (
    MAX_FILE_BYTES,
    MAX_FILES_PER_CASE,
    kind_of,
    pdf_is_scanned,
    pdf_page_count,
)
from app.storage.documents import delete_document, document_path, save_document

router = APIRouter(prefix="/api/v1/cases/{case_id}/documents")

EDITABLE_STATUSES = {"未実行", "確認中", "失敗"}  # R-03-7
STATE_MESSAGE = "実行中・確定済みの案件の書類は変更できません"


class DocumentView(BaseModel):
    id: uuid.UUID
    file_name: str
    kind: str
    parent_document_id: uuid.UUID | None
    size_bytes: int
    page_count: int | None
    is_scanned: bool
    read_status: str
    skip_reason: str | None


class CaseWithRerun(CaseSummary):
    needs_rerun: bool


class DocumentsOut(BaseModel):
    documents: list[DocumentView]
    case: CaseWithRerun


class CaseRerunOut(BaseModel):
    case: CaseWithRerun


def case_with_rerun(db: Session, case: Case) -> CaseWithRerun:
    return CaseWithRerun(**summarize(db, case).model_dump(), needs_rerun=case.needs_rerun)


def document_views(db: Session, case_id: uuid.UUID) -> list[DocumentView]:
    """読込状態は、その案件の最新の実行の T-08。無ければ「未読込」（ADR-005）。"""
    latest_run = db.scalar(
        select(Run.id).where(Run.case_id == case_id).order_by(Run.started_at.desc()).limit(1)
    )
    statuses: dict[uuid.UUID, RunDocument] = {}
    if latest_run is not None:
        statuses = {
            row.document_id: row
            for row in db.scalars(select(RunDocument).where(RunDocument.run_id == latest_run))
        }
    documents = db.scalars(
        select(Document).where(Document.case_id == case_id).order_by(Document.created_at)
    )
    views = []
    for document in documents:
        state = statuses.get(document.id)
        views.append(
            DocumentView(
                id=document.id,
                file_name=document.file_name,
                kind=document.kind,
                parent_document_id=document.parent_document_id,
                size_bytes=document.size_bytes,
                page_count=document.page_count,
                is_scanned=document.is_scanned,
                read_status=state.status if state else "未読込",
                skip_reason=state.skip_reason if state else None,
            )
        )
    return views


def _storage_root(request: Request) -> Path:
    return resolve_from_root(request.app.state.settings["DOCUMENT_STORAGE_DIR"])


def _metadata(document: Document) -> dict[str, Any]:
    return {
        "file_name": document.file_name,
        "kind": document.kind,
        "size_bytes": document.size_bytes,
    }


def _mark_rerun(case: Case) -> None:
    if case.status in {"確認中", "失敗"}:  # R-03-6
        case.needs_rerun = True


@router.post("", status_code=201, response_model=DocumentsOut)
async def add_documents(
    case_id: uuid.UUID,
    request: Request,
    user: AuthUser,
    db: Db,
    version: Annotated[int, Form()],
    files: Annotated[list[UploadFile] | None, File()] = None,
) -> DocumentsOut:
    """API-09。1 つでも規則に反すれば、どれも保存しない。"""
    if not files:
        raise ApiError(
            "E-VALIDATION",
            "書類を選んでください",
            [{"field": "files", "rule": "", "message": "書類を選んでください"}],
        )
    case = load_case_for_update(db, case_id, version)
    if case.status not in EDITABLE_STATUSES:
        raise ApiError("E-STATE", STATE_MESSAGE)

    accepted: list[tuple[str, str, bytes]] = []
    for upload in files:
        name = upload.filename or ""
        content = await upload.read(MAX_FILE_BYTES + 1)
        kind = kind_of(name, content)
        if kind is None:
            raise ApiError(
                "E-UNSUPPORTED-FILE", f"対応していない形式です（.xlsx / .pdf / .eml のみ）: {name}"
            )
        if len(content) > MAX_FILE_BYTES:
            raise ApiError("E-FILE-TOO-LARGE", f"1 ファイルの上限（20MB）を超えています: {name}")
        accepted.append((name, kind, content))

    existing = db.scalar(
        select(func.count())
        .select_from(Document)
        .where(Document.case_id == case.id, Document.parent_document_id.is_(None))
    )
    if (existing or 0) + len(accepted) > MAX_FILES_PER_CASE:
        raise ApiError("E-TOO-MANY-FILES", "1 案件の上限（20 ファイル）を超えています")

    root = _storage_root(request)
    saved: list[Path] = []
    try:
        for name, kind, content in accepted:
            document_id = uuid.uuid4()
            path = document_path(root, case.id, document_id, name[name.rfind(".") :].lower())
            save_document(path, content)
            saved.append(path)
            document = Document(
                id=document_id,
                case_id=case.id,
                file_name=name,
                kind=kind,
                size_bytes=len(content),
                sha256=hashlib.sha256(content).hexdigest(),
                storage_path=str(path),
                page_count=pdf_page_count(content) if kind == "pdf" else None,
                is_scanned=pdf_is_scanned(content) if kind == "pdf" else False,
                uploaded_by=user.id,
                created_at=datetime.now(UTC),
            )
            db.add(document)
            db.flush()
            record_case_history(
                db,
                case_id=case.id,
                user_id=user.id,
                action_type="document_added",
                after=_metadata(document),
            )
        _mark_rerun(case)
        case.version += 1
        case.updated_at = datetime.now(UTC)
        db.flush()
    except BaseException:
        for path in saved:  # データベースに残らなかったファイルは消す
            delete_document(path)
        raise
    return DocumentsOut(documents=document_views(db, case.id), case=case_with_rerun(db, case))


@router.delete("/{document_id}", response_model=CaseRerunOut)
def remove_document(
    case_id: uuid.UUID,
    document_id: uuid.UUID,
    user: AuthUser,
    db: Db,
    version: Annotated[int, Query()],
) -> CaseRerunOut:
    """API-10。.eml を外すと、その添付も外れる（CASCADE）。"""
    case = load_case_for_update(db, case_id, version)
    document = db.get(Document, document_id)
    if document is None or document.case_id != case.id or document.parent_document_id is not None:
        raise ApiError("E-NOT-FOUND")
    if case.status not in EDITABLE_STATUSES:
        raise ApiError("E-STATE", STATE_MESSAGE)
    attachments = db.scalars(
        select(Document).where(Document.parent_document_id == document.id)
    ).all()
    paths = [Path(document.storage_path), *(Path(a.storage_path) for a in attachments)]
    metadata = _metadata(document)
    db.delete(document)
    _mark_rerun(case)
    case.version += 1
    case.updated_at = datetime.now(UTC)
    record_case_history(
        db, case_id=case.id, user_id=user.id, action_type="document_removed", before=metadata
    )
    db.flush()
    for path in paths:
        delete_document(path)
    return CaseRerunOut(case=case_with_rerun(db, case))

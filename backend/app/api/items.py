"""API-14 品目の表、API-15 項目の詳細、API-16 PDF のページ画像（07-api-ipo.md）。"""

import uuid
from datetime import datetime
from pathlib import Path

from fastapi import APIRouter, Response
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import AuthUser, Db
from app.api.documents import CaseWithRerun, case_with_rerun
from app.api.errors import ApiError
from app.db.models import (
    Case,
    CaseVersion,
    Document,
    FieldCitation,
    FieldConflict,
    FieldHistory,
    ItemLine,
    LineField,
    Run,
    User,
)
from app.domain.case_metrics import JST
from app.domain.validation import FIELDS
from app.pdf import page_image_png

router = APIRouter(prefix="/api/v1")

PAGE_IMAGE_SIDE = 1600  # API-16 の長辺（px）


class FieldCell(BaseModel):
    item_id: uuid.UUID
    field_name: str
    value: str | None
    judgement: str
    confirmed: bool
    reason: str | None
    auto_fixed: bool
    manually_edited: bool
    inch_original: str | None


class Counters(BaseModel):
    warn: int
    check: int


class Line(BaseModel):
    item_id: uuid.UUID
    line_no: int
    is_manually_added: bool
    source_label: str
    fields: list[FieldCell]


class LatestVersion(BaseModel):
    version_no: int
    confirmed_at: datetime
    confirmed_by_name: str


class ItemsOut(BaseModel):
    case: CaseWithRerun
    lines: list[Line]
    unresolved_count: Counters
    latest_version: LatestVersion | None
    last_run_finished_at: datetime | None


def field_cell(field: LineField) -> FieldCell:
    return FieldCell(
        item_id=field.item_line_id,
        field_name=field.field_name,
        value=field.value,
        judgement=field.judgement,
        confirmed=field.confirmed_at is not None,
        reason=field.reason,
        auto_fixed=field.auto_fixed_from is not None,
        manually_edited=field.is_manually_edited,
        inch_original=field.inch_original,
    )


def count_unresolved(fields: list[LineField]) -> Counters:
    """確認済みでない警告・要確認の数（R-06-4）。"""
    open_fields = [f for f in fields if f.confirmed_at is None]
    return Counters(
        warn=sum(f.judgement == "warn" for f in open_fields),
        check=sum(f.judgement == "check" for f in open_fields),
    )


def manual_label(name: str, added_at: datetime | None) -> str:
    """R-09-5。日時は日本時間の「YYYY-MM-DD HH:mm」（モック S-04 と同じ）。"""
    when = added_at.astimezone(JST).strftime("%Y-%m-%d %H:%M") if added_at else ""
    return f"手入力（{name}、{when}）"


def load_result_case(db: Session, case_id: uuid.UUID) -> Case:
    case = db.get(Case, case_id)
    if case is None:
        raise ApiError("E-NOT-FOUND")
    if case.status not in {"確認中", "確定済み"} or case.current_run_id is None:
        raise ApiError("E-STATE", "この案件にはまだ結果がありません")
    return case


def build_lines(db: Session, case: Case) -> tuple[list[Line], list[LineField]]:
    lines = list(
        db.scalars(
            select(ItemLine)
            .where(ItemLine.run_id == case.current_run_id)
            .order_by(ItemLine.line_no)
        )
    )
    line_ids = [line.id for line in lines]
    fields = list(db.scalars(select(LineField).where(LineField.item_line_id.in_(line_ids))))
    by_line: dict[uuid.UUID, dict[str, LineField]] = {}
    for field in fields:
        by_line.setdefault(field.item_line_id, {})[field.field_name] = field

    # 各行の最初の引用元（sort_order が最小のもの。同じなら項目の並びの先）のファイル名
    order = {name: index for index, name in enumerate(FIELDS)}
    first_file: dict[uuid.UUID, tuple[int, int, str]] = {}
    for line_id, field_name, sort_order, file_name in db.execute(
        select(
            LineField.item_line_id,
            LineField.field_name,
            FieldCitation.sort_order,
            Document.file_name,
        )
        .join(FieldCitation, FieldCitation.line_field_id == LineField.id)
        .join(Document, Document.id == FieldCitation.document_id)
        .where(LineField.item_line_id.in_(line_ids))
    ):
        key = (sort_order, order.get(field_name, len(FIELDS)), file_name)
        if line_id not in first_file or key < first_file[line_id]:
            first_file[line_id] = key

    adders = {
        user.id: user.display_name
        for user in db.scalars(
            select(User).where(User.id.in_({line.added_by for line in lines if line.added_by}))
        )
    }
    result = []
    for line in lines:
        if line.is_manually_added:
            label = manual_label(
                adders.get(line.added_by, "") if line.added_by else "", line.added_at
            )
        else:
            label = first_file[line.id][2] if line.id in first_file else ""
        cells = by_line.get(line.id, {})
        result.append(
            Line(
                item_id=line.id,
                line_no=line.line_no,
                is_manually_added=line.is_manually_added,
                source_label=label,
                fields=[field_cell(cells[name]) for name in FIELDS if name in cells],
            )
        )
    return result, fields


@router.get("/cases/{case_id}/items", response_model=ItemsOut)
def list_items(case_id: uuid.UUID, user: AuthUser, db: Db) -> ItemsOut:
    case = load_result_case(db, case_id)
    lines, fields = build_lines(db, case)
    latest = None
    if case.status == "確定済み":
        row = db.execute(
            select(CaseVersion, User.display_name)
            .join(User, User.id == CaseVersion.confirmed_by)
            .where(CaseVersion.case_id == case.id)
            .order_by(CaseVersion.version_no.desc())
            .limit(1)
        ).first()
        if row is not None:
            version, name = row
            latest = LatestVersion(
                version_no=version.version_no,
                confirmed_at=version.confirmed_at,
                confirmed_by_name=name,
            )
    last_finished = db.scalar(
        select(Run.finished_at)
        .where(Run.case_id == case.id, Run.finished_at.is_not(None))
        .order_by(Run.finished_at.desc())
        .limit(1)
    )
    return ItemsOut(
        case=case_with_rerun(db, case),
        lines=lines,
        unresolved_count=count_unresolved(fields),
        latest_version=latest,
        last_run_finished_at=last_finished,
    )


class FieldDetail(FieldCell):
    auto_fixed_from: str | None
    auto_fix_reason: str | None
    confirmed_comment: str | None
    confirmed_by_name: str | None
    confirmed_at: datetime | None


class Citation(BaseModel):
    document_id: uuid.UUID
    file_name: str
    kind: str
    location: str
    page: int | None
    text_snippet: str


class Conflict(BaseModel):
    candidate_id: uuid.UUID
    candidate_value: str
    document_id: uuid.UUID
    file_name: str
    location: str
    page: int | None
    text_snippet: str


class History(BaseModel):
    action_type: str
    before_value: str | None
    after_value: str | None
    comment: str | None
    user_name: str
    created_at: datetime


class FieldDetailOut(BaseModel):
    field: FieldDetail
    citations: list[Citation]
    conflicts: list[Conflict]
    histories: list[History]


def load_field(db: Session, case_id: uuid.UUID, item_id: uuid.UUID, field_name: str) -> LineField:
    """採用中の実行の品目行の項目。field_name は 11 項目のどれか（違えば E-VALIDATION）。"""
    if field_name not in FIELDS:
        raise ApiError(
            "E-VALIDATION",
            details=[{"field": "field_name", "rule": "", "message": "11 項目のどれかです"}],
        )
    case = db.get(Case, case_id)
    line = db.get(ItemLine, item_id)
    if (
        case is None
        or line is None
        or line.case_id != case.id
        or line.run_id != case.current_run_id
    ):
        raise ApiError("E-NOT-FOUND")
    field = db.scalar(
        select(LineField).where(
            LineField.item_line_id == line.id, LineField.field_name == field_name
        )
    )
    if field is None:
        raise ApiError("E-NOT-FOUND")
    return field


@router.get(
    "/cases/{case_id}/items/{item_id}/fields/{field_name}/detail", response_model=FieldDetailOut
)
def field_detail(
    case_id: uuid.UUID, item_id: uuid.UUID, field_name: str, user: AuthUser, db: Db
) -> FieldDetailOut:
    field = load_field(db, case_id, item_id, field_name)
    confirmer = db.get(User, field.confirmed_by) if field.confirmed_by else None
    citations = db.execute(
        select(FieldCitation, Document)
        .join(Document, Document.id == FieldCitation.document_id)
        .where(FieldCitation.line_field_id == field.id)
        .order_by(FieldCitation.sort_order)
    ).all()
    conflicts = db.execute(
        select(FieldConflict, Document.file_name)
        .join(Document, Document.id == FieldConflict.document_id)
        .where(FieldConflict.line_field_id == field.id)
        .order_by(Document.file_name, FieldConflict.location)
    ).all()
    histories = db.execute(
        select(FieldHistory, User.display_name)
        .join(User, User.id == FieldHistory.user_id)
        .where(FieldHistory.line_field_id == field.id)
        .order_by(FieldHistory.created_at)
    ).all()
    return FieldDetailOut(
        field=FieldDetail(
            **field_cell(field).model_dump(),
            auto_fixed_from=field.auto_fixed_from,
            auto_fix_reason=field.auto_fix_reason,
            confirmed_comment=field.confirmed_comment,
            confirmed_by_name=confirmer.display_name if confirmer else None,
            confirmed_at=field.confirmed_at,
        ),
        citations=[
            Citation(
                document_id=document.id,
                file_name=document.file_name,
                kind=document.kind,
                location=citation.location,
                page=citation.page,
                text_snippet=citation.text_snippet,
            )
            for citation, document in citations
        ],
        conflicts=[
            Conflict(
                candidate_id=conflict.id,
                candidate_value=conflict.candidate_value,
                document_id=conflict.document_id,
                file_name=file_name,
                location=conflict.location,
                page=conflict.page,
                text_snippet=conflict.text_snippet,
            )
            for conflict, file_name in conflicts
        ],
        histories=[
            History(
                action_type=history.action_type,
                before_value=history.before_value,
                after_value=history.after_value,
                comment=history.comment,
                user_name=name,
                created_at=history.created_at,
            )
            for history, name in histories
        ],
    )


@router.get("/documents/{document_id}/pages/{page}.png")
def page_image(document_id: uuid.UUID, page: int, user: AuthUser, db: Db) -> Response:
    """原本の PDF の 1 ページを長辺 1600px の PNG にする。保存はしない（06-data-model.md）。"""
    document = db.get(Document, document_id)
    if document is None or document.kind != "pdf" or page < 1:
        raise ApiError("E-NOT-FOUND")
    if document.page_count is not None and page > document.page_count:
        raise ApiError("E-NOT-FOUND")
    try:
        content = Path(document.storage_path).read_bytes()
    except OSError as error:
        raise ApiError("E-NOT-FOUND") from error
    try:
        image = page_image_png(content, page, PAGE_IMAGE_SIDE)
    except IndexError as error:
        raise ApiError("E-NOT-FOUND") from error
    if image is None:
        raise ApiError("E-INTERNAL", "原本のページを表示できません")
    return Response(content=image, media_type="image/png")

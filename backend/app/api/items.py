"""API-14 品目の表、API-15 項目の詳細、API-16 PDF のページ画像（07-api-ipo.md）。"""

import uuid
from datetime import UTC, datetime
from pathlib import Path
from typing import Annotated, Any

from fastapi import APIRouter, Query, Response
from pydantic import BaseModel, Field
from sqlalchemy import Engine, delete, func, select, update
from sqlalchemy.orm import Session

from app.agent.tools.save import MAX_ROWS
from app.agent.tools.standards import load_standards
from app.api.cases import load_case_for_update
from app.api.deps import AuthUser, CurrentUser, Db
from app.api.documents import CaseWithRerun, case_with_rerun
from app.api.errors import ApiError
from app.db.history import record_case_history
from app.db.models import (
    Case,
    CaseVersion,
    CorrectionExample,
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
from app.domain.field_edit import normalize_value, value_error
from app.domain.validation import FIELDS, FieldState, LineState, Source, rejudge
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


def check_field_name(field_name: str) -> None:
    if field_name not in FIELDS:
        raise ApiError(
            "E-VALIDATION",
            details=[{"field": "field_name", "rule": "", "message": "11 項目のどれかです"}],
        )


def load_field(db: Session, case_id: uuid.UUID, item_id: uuid.UUID, field_name: str) -> LineField:
    """採用中の実行の品目行の項目。field_name は 11 項目のどれか（違えば E-VALIDATION）。"""
    check_field_name(field_name)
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


# ---------------------------------------------------------------- API-17・API-18

EDIT_STATE_MESSAGE = "確定済みの版は変更できません。確定を解除してください"


class FieldChangeOut(BaseModel):
    affected_fields: list[FieldCell]
    unresolved_count: Counters
    new_version: int


class FieldEditInput(BaseModel):
    version: int = Field(ge=1)
    value: str | None = None
    candidate_id: uuid.UUID | None = None
    reason: str | None = None  # 修正理由（任意。R-10-2）


class ConfirmationInput(BaseModel):
    version: int = Field(ge=1)
    comment: str | None = None  # 任意（ADR-012）


def _invalid(field: str, rule: str, message: str) -> ApiError:
    return ApiError("E-VALIDATION", message, [{"field": field, "rule": rule, "message": message}])


def load_case_for_edit(db: Session, case_id: uuid.UUID, version: int) -> Case:
    """楽観ロックのうえで、確認中の案件だけを通す（R-10-5, R-12-5）。"""
    case = load_case_for_update(db, case_id, version)
    if case.status != "確認中" or case.current_run_id is None:
        raise ApiError("E-STATE", EDIT_STATE_MESSAGE)
    return case


def run_fields(db: Session, run_id: str) -> list[LineField]:
    return list(
        db.scalars(
            select(LineField)
            .join(ItemLine, ItemLine.id == LineField.item_line_id)
            .where(ItemLine.run_id == run_id)
        )
    )


def judge_states(db: Session, run_id: str) -> tuple[list[LineState], list[LineField]]:
    """かけ直しに要るだけの作業領域（値・印・確認済み・候補）。引用元は読まない。

    R-10-1 でかけ直す規則（(a)(b)(c)(e)(f) と長さ）は引用元を見ない。200 行の引用元（約 2,200 件）を
    読むと API-17 が 1 秒（N-02）に収まらないため、TOOL-09 の load_lines は使わない。
    """
    lines = list(
        db.scalars(select(ItemLine).where(ItemLine.run_id == run_id).order_by(ItemLine.line_no))
    )
    fields = run_fields(db, run_id)
    conflicts: dict[uuid.UUID, list[tuple[str, Source]]] = {}
    for conflict in db.scalars(  # 2,200 件の IN ではなく、実行で絞って結合する
        select(FieldConflict)
        .join(LineField, LineField.id == FieldConflict.line_field_id)
        .join(ItemLine, ItemLine.id == LineField.item_line_id)
        .where(ItemLine.run_id == run_id)
    ):
        source = Source(str(conflict.document_id), "", conflict.location, conflict.page)
        conflicts.setdefault(conflict.line_field_id, []).append((conflict.candidate_value, source))
    by_line: dict[uuid.UUID, dict[str, FieldState]] = {}
    for f in fields:
        by_line.setdefault(f.item_line_id, {})[f.field_name] = FieldState(
            value=f.value,
            unreadable=f.unreadable,
            manually_edited=f.is_manually_edited,
            confirmed=f.confirmed_at is not None,
            candidates=conflicts.get(f.id, []),
            judgement=f.judgement,
            rule=f.rule,
            reason=f.reason,
        )
    states = [
        LineState(
            id=str(line.id),
            line_no=line.line_no,
            source_document_id=str(line.source_document_id) if line.source_document_id else None,
            fields={
                name: by_line.get(line.id, {}).get(name) or FieldState(value=None)
                for name in FIELDS
            },
            is_manually_added=line.is_manually_added,
        )
        for line in lines
    ]
    return states, fields


def rejudge_run(db: Session, run_id: str) -> tuple[set[uuid.UUID], list[LineField]]:
    """その実行の全品目行に規則の検証をかけ直す（R-10-1）。

    判定が変わった T-10 の id と、読んだ全項目（判定は更新済み）を返す。項目は change_out に渡して、
    読み直さない（200 行で N-02 の 1 秒に収めるため）。
    """
    db.flush()
    bind = db.get_bind()
    engine = bind if isinstance(bind, Engine) else bind.engine
    states, fields = judge_states(db, run_id)
    judged = rejudge(states, load_standards(engine))
    stored = {(f.item_line_id, f.field_name): f for f in fields}
    changed: set[uuid.UUID] = set()
    for line in judged:
        for name, state in line.fields.items():
            field = stored.get((uuid.UUID(line.id), name))
            if field is None:
                continue
            new = (state.judgement, state.rule, state.reason)
            if (field.judgement, field.rule, field.reason) != new:
                field.judgement, field.rule, field.reason = new
                changed.add(field.id)
    db.flush()
    return changed, fields


def change_out(
    db: Session,
    case: Case,
    field_ids: set[uuid.UUID],
    fields: list[LineField] | None = None,
) -> FieldChangeOut:
    if fields is None:
        fields = run_fields(db, str(case.current_run_id))
    order = {name: index for index, name in enumerate(FIELDS)}
    affected = sorted(
        (f for f in fields if f.id in field_ids),
        key=lambda f: (str(f.item_line_id), order[f.field_name]),
    )
    return FieldChangeOut(
        affected_fields=[field_cell(f) for f in affected],
        unresolved_count=count_unresolved(fields),
        new_version=case.version,
    )


EXAMPLE_KINDS = frozenset({"xlsx", "pdf", "eml"})


def correction_example(
    db: Session,
    case: Case,
    field: LineField,
    user: CurrentUser,
    before: str | None,
    after: str | None,
    reason: str | None,
) -> CorrectionExample:
    """T-17 の修正の例 1 件（R-17-1, R-17-2）。規格はその行の std、形式は最初の引用元の書類。"""
    db.flush()
    standard = db.scalar(
        select(LineField.value).where(
            LineField.item_line_id == field.item_line_id, LineField.field_name == "std"
        )
    )
    kind = db.scalar(
        select(Document.kind)
        .join(FieldCitation, FieldCitation.document_id == Document.id)
        .where(FieldCitation.line_field_id == field.id)
        .order_by(FieldCitation.sort_order)
        .limit(1)
    )
    return CorrectionExample(
        id=uuid.uuid4(),
        case_id=case.id,
        user_id=user.id,
        field_name=field.field_name,
        before_value=before,
        after_value=after,
        reason=reason,
        standard=standard,
        document_kind=kind if kind in EXAMPLE_KINDS else None,
    )


def bump(case: Case) -> None:
    case.version += 1
    case.updated_at = datetime.now(UTC)


@router.patch("/cases/{case_id}/items/{item_id}/fields/{field_name}", response_model=FieldChangeOut)
def edit_field(
    case_id: uuid.UUID,
    item_id: uuid.UUID,
    field_name: str,
    body: FieldEditInput,
    user: AuthUser,
    db: Db,
) -> FieldChangeOut:
    """API-17。値を直すか候補を選び、全行に検証をかけ直す。"""
    check_field_name(field_name)
    by_value = "value" in body.model_fields_set
    if by_value == (body.candidate_id is not None):
        raise _invalid("value", "", "入力の内容を確かめてください")  # 画面は片方だけを送る
    value = normalize_value(body.value)
    reason = (body.reason or "").strip() or None
    if reason is not None and len(reason) > 500:
        raise _invalid("reason", "R-10-2", "入力の内容を確かめてください")
    if by_value:
        message = value_error(field_name, value)
        if message:
            raise _invalid("value", "R-10-4", message)
    case = load_case_for_edit(db, case_id, body.version)
    field = load_field(db, case.id, item_id, field_name)
    before = field.value
    if body.candidate_id is not None:
        candidate = db.get(FieldConflict, body.candidate_id)
        if candidate is None or candidate.line_field_id != field.id:
            raise ApiError("E-NOT-FOUND")
        value = candidate.candidate_value
        db.execute(delete(FieldCitation).where(FieldCitation.line_field_id == field.id))
        db.add(  # 選んだ候補の書類・位置を引用元にする（R-10-6）
            FieldCitation(
                id=uuid.uuid4(),
                line_field_id=field.id,
                document_id=candidate.document_id,
                location=candidate.location,
                page=candidate.page,
                text_snippet=candidate.text_snippet,
                sort_order=0,
            )
        )
    field.value = value
    field.is_manually_edited = True
    field.confirmed_comment = field.confirmed_by = field.confirmed_at = None  # R-11-3
    db.add(
        FieldHistory(
            id=uuid.uuid4(),
            line_field_id=field.id,
            user_id=user.id,
            action_type="pick_candidate" if body.candidate_id is not None else "edit",
            before_value=before,
            after_value=value,
            comment=reason,
        )
    )
    db.add(correction_example(db, case, field, user, before, value, reason))
    changed, fields = rejudge_run(db, str(case.current_run_id))
    changed.add(field.id)
    bump(case)
    db.flush()
    return change_out(db, case, changed, fields)


@router.post(
    "/cases/{case_id}/items/{item_id}/fields/{field_name}/confirmations",
    response_model=FieldChangeOut,
)
def confirm_field(
    case_id: uuid.UUID,
    item_id: uuid.UUID,
    field_name: str,
    body: ConfirmationInput,
    user: AuthUser,
    db: Db,
) -> FieldChangeOut:
    """API-18。値を変えずに確認済みにする。コメントは任意（R-11-1、ADR-012）。"""
    check_field_name(field_name)
    comment = (body.comment or "").strip() or None
    if comment is not None and len(comment) > 500:
        raise _invalid("comment", "", "入力の内容を確かめてください")
    case = load_case_for_edit(db, case_id, body.version)
    field = load_field(db, case.id, item_id, field_name)
    if field.judgement == "ok" or field.confirmed_at is not None:
        raise ApiError("E-STATE", "この項目は確認済みにする対象ではありません")
    confirm(field, user, comment)
    db.add(
        FieldHistory(
            id=uuid.uuid4(),
            line_field_id=field.id,
            user_id=user.id,
            action_type="confirm",
            comment=comment,
        )
    )
    bump(case)
    db.flush()
    return change_out(db, case, {field.id})


def confirm(field: LineField, user: CurrentUser, comment: str | None) -> None:
    field.confirmed_comment = comment
    field.confirmed_by = user.id
    field.confirmed_at = datetime.now(UTC)


# ---------------------------------------------------------------- API-19・API-20


class VersionInput(BaseModel):
    version: int = Field(ge=1)


class LineAddedOut(BaseModel):
    line: Line
    unresolved_count: Counters
    new_version: int


class Renumbered(BaseModel):
    item_id: uuid.UUID
    line_no: int


class LineDeletedOut(BaseModel):
    deleted_item_id: uuid.UUID
    affected_fields: list[FieldCell]
    renumbered: list[Renumbered]
    unresolved_count: Counters
    new_version: int


@router.post("/cases/{case_id}/items", status_code=201, response_model=LineAddedOut)
def add_line(case_id: uuid.UUID, body: VersionInput, user: AuthUser, db: Db) -> LineAddedOut:
    """API-19。空の行を末尾に足す。引用元は「手入力（{操作者}、{日時}）」（R-10-3）。"""
    case = load_case_for_edit(db, case_id, body.version)
    run_id = str(case.current_run_id)
    count = db.scalar(select(func.count()).select_from(ItemLine).where(ItemLine.run_id == run_id))
    if (count or 0) >= MAX_ROWS:
        raise ApiError("E-STATE", f"品目は {MAX_ROWS} 行までです")  # R-05-9
    last = db.scalar(select(func.max(ItemLine.line_no)).where(ItemLine.run_id == run_id))
    line = ItemLine(
        id=uuid.uuid4(),
        case_id=case.id,
        run_id=run_id,
        line_no=(last or 0) + 1,
        is_manually_added=True,
        added_by=user.id,
        added_at=datetime.now(UTC),
    )
    db.add(line)
    db.flush()
    for name in FIELDS:  # 空欄。手入力の印を付け、必須項目の警告は検証のかけ直しで付ける
        db.add(
            LineField(
                id=uuid.uuid4(), item_line_id=line.id, field_name=name, is_manually_edited=True
            )
        )
    rejudge_run(db, run_id)
    record_case_history(
        db,
        case_id=case.id,
        user_id=user.id,
        action_type="line_added",
        after={"line_no": line.line_no},
    )
    bump(case)
    db.flush()
    lines, fields = build_lines(db, case)
    return LineAddedOut(
        line=next(ln for ln in lines if ln.item_id == line.id),
        unresolved_count=count_unresolved(fields),
        new_version=case.version,
    )


def line_snapshot(db: Session, line: ItemLine) -> dict[str, Any]:
    """消す行の中身（No・11 項目の値と判定・引用元）。T-14 の before_data（R-10-2）。"""
    fields: dict[str, Any] = {}
    for field in db.scalars(select(LineField).where(LineField.item_line_id == line.id)):
        citations = db.execute(
            select(FieldCitation, Document.file_name)
            .join(Document, Document.id == FieldCitation.document_id)
            .where(FieldCitation.line_field_id == field.id)
            .order_by(FieldCitation.sort_order)
        ).all()
        fields[field.field_name] = {
            "value": field.value,
            "judgement": field.judgement,
            "reason": field.reason,
            "citations": [
                {"file_name": name, "location": c.location, "page": c.page} for c, name in citations
            ],
        }
    return {"line_no": line.line_no, "is_manually_added": line.is_manually_added, "fields": fields}


@router.delete("/cases/{case_id}/items/{item_id}", response_model=LineDeletedOut)
def delete_line(
    case_id: uuid.UUID,
    item_id: uuid.UUID,
    version: Annotated[int, Query(ge=1)],
    user: AuthUser,
    db: Db,
) -> LineDeletedOut:
    """API-20。行を消して No を詰め、重複の判定をかけ直す。"""
    case = load_case_for_edit(db, case_id, version)
    run_id = str(case.current_run_id)
    line = db.get(ItemLine, item_id)
    if line is None or line.case_id != case.id or line.run_id != run_id:
        raise ApiError("E-NOT-FOUND")
    record_case_history(
        db,
        case_id=case.id,
        user_id=user.id,
        action_type="line_deleted",
        before=line_snapshot(db, line),
    )
    db.execute(delete(ItemLine).where(ItemLine.id == line.id))  # T-10〜T-13 は CASCADE
    db.flush()
    remaining = list(
        db.scalars(select(ItemLine).where(ItemLine.run_id == run_id).order_by(ItemLine.line_no))
    )
    before = {ln.id: ln.line_no for ln in remaining}
    # No の一意制約にかからないよう、いったん重ならない値に逃がしてから 1 から振り直す
    db.execute(
        update(ItemLine).where(ItemLine.run_id == run_id).values(line_no=ItemLine.line_no + 100000)
    )
    db.flush()
    renumbered = []
    for no, ln in enumerate(remaining, start=1):
        db.refresh(ln)
        ln.line_no = no
        if before[ln.id] != no:
            renumbered.append(Renumbered(item_id=ln.id, line_no=no))
    db.flush()
    changed, fields = rejudge_run(db, run_id)
    bump(case)
    db.flush()
    out = change_out(db, case, changed, fields)
    return LineDeletedOut(
        deleted_item_id=item_id,
        affected_fields=out.affected_fields,
        renumbered=renumbered,
        unresolved_count=out.unresolved_count,
        new_version=case.version,
    )

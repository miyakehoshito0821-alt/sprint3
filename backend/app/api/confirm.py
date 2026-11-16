"""API-21 確定、API-22 確定解除（07-api-ipo.md）。"""

import uuid
from datetime import UTC, datetime
from typing import Any
from urllib.parse import quote

from fastapi import APIRouter, Response
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.cases import CaseSummary, load_case_for_update, summarize
from app.api.deps import AuthUser, Db
from app.api.errors import ApiError
from app.api.items import count_unresolved, run_fields
from app.db.history import record_case_history
from app.db.models import Case, CaseVersion, Document, FieldCitation, ItemLine, LineField
from app.domain.case_state import check_transition
from app.domain.item_list_excel import build_workbook, excel_file_name, source_reference
from app.domain.validation import FIELDS

router = APIRouter(prefix="/api/v1/cases")


class ConfirmInput(BaseModel):
    version: int = Field(ge=1)


class UnconfirmInput(BaseModel):
    version: int = Field(ge=1)
    reason: str


class ConfirmOut(BaseModel):
    case: CaseSummary
    version_no: int


class UnconfirmOut(BaseModel):
    case: CaseSummary


def build_snapshot(db: Session, run_id: str) -> list[list[Any]]:
    """全品目行を No の順に 13 列（No・11 項目の値・引用元列）にする（R-12-4, R-13-5）。"""
    lines = list(
        db.scalars(select(ItemLine).where(ItemLine.run_id == run_id).order_by(ItemLine.line_no))
    )
    values: dict[tuple[uuid.UUID, str], str | None] = {}
    for field in db.scalars(
        select(LineField).where(LineField.item_line_id.in_([line.id for line in lines]))
    ):
        values[(field.item_line_id, field.field_name)] = field.value
    order = {name: index for index, name in enumerate(FIELDS)}
    sources: dict[uuid.UUID, list[tuple[int, int, str]]] = {}
    for line_id, field_name, sort_order, file_name, location in db.execute(
        select(
            LineField.item_line_id,
            LineField.field_name,
            FieldCitation.sort_order,
            Document.file_name,
            FieldCitation.location,
        )
        .join(FieldCitation, FieldCitation.line_field_id == LineField.id)
        .join(Document, Document.id == FieldCitation.document_id)
        .where(LineField.item_line_id.in_([line.id for line in lines]))
    ):
        sources.setdefault(line_id, []).append(
            (order[field_name], sort_order, f"{file_name} {location}")
        )
    rows: list[list[Any]] = []
    for line in lines:
        source = source_reference(sources.get(line.id, []), manual=line.is_manually_added)
        rows.append([line.line_no, *(values.get((line.id, name)) for name in FIELDS), source])
    return rows


@router.post("/{case_id}/confirm", response_model=ConfirmOut)
def confirm_case(case_id: uuid.UUID, body: ConfirmInput, user: AuthUser, db: Db) -> ConfirmOut:
    """API-21。確認中で、再実行が要らず、品目が 1 行以上で、未解消が 0 なら版を作る。"""
    case = load_case_for_update(db, case_id, body.version)
    if case.status != "確認中" or case.current_run_id is None:
        raise ApiError("E-STATE", "確認中の案件だけ確定できます")
    if case.needs_rerun:  # R-12-2
        raise ApiError("E-STATE", "書類が変更されたため、再実行が完了するまで確定できません")
    run_id = case.current_run_id
    rows = build_snapshot(db, run_id)
    if not rows:  # R-12-3
        raise ApiError("E-STATE", "品目が 0 行のままでは確定できません")
    counts = count_unresolved(run_fields(db, run_id))
    remaining = counts.warn + counts.check
    if remaining:  # R-12-1
        raise ApiError(
            "E-STATE",
            f"要確認・警告が {remaining} 件残っています。"
            "値を直すか「確認済み」にすると確定できます",
        )
    check_transition(case.status, "確定済み")
    latest = db.scalar(
        select(func.max(CaseVersion.version_no)).where(CaseVersion.case_id == case.id)
    )
    version_no = (latest or 0) + 1
    now = datetime.now(UTC)
    db.add(
        CaseVersion(
            id=uuid.uuid4(),
            case_id=case.id,
            version_no=version_no,
            snapshot_data={"rows": rows},
            line_count=len(rows),
            confirmed_by=user.id,
            confirmed_at=now,
        )
    )
    case.status = "確定済み"
    if case.first_confirmed_at is None:  # R-04-6
        case.first_confirmed_at = now
    case.version += 1
    case.updated_at = now
    record_case_history(
        db,
        case_id=case.id,
        user_id=user.id,
        action_type="confirmed",
        after={"version_no": version_no},
    )
    db.flush()
    return ConfirmOut(case=summarize(db, case), version_no=version_no)


@router.post("/{case_id}/unconfirm", response_model=UnconfirmOut)
def unconfirm_case(
    case_id: uuid.UUID, body: UnconfirmInput, user: AuthUser, db: Db
) -> UnconfirmOut:
    """API-22。理由つきで確認中に戻す。版の中身は変えない（R-12-7）。"""
    reason = body.reason.strip()
    if not reason:  # R-12-6
        raise ApiError(
            "E-VALIDATION",
            "理由を入力してください",
            [{"field": "reason", "rule": "R-12-6", "message": "理由を入力してください"}],
        )
    if len(reason) > 500:
        raise ApiError(
            "E-VALIDATION",
            details=[{"field": "reason", "rule": "", "message": "入力の内容を確かめてください"}],
        )
    case: Case = load_case_for_update(db, case_id, body.version)
    if case.status != "確定済み":
        raise ApiError("E-STATE", "確定済みの案件だけ確定を解除できます")
    check_transition(case.status, "確認中")
    latest = db.scalar(
        select(CaseVersion)
        .where(CaseVersion.case_id == case.id)
        .order_by(CaseVersion.version_no.desc())
        .limit(1)
    )
    if latest is None:
        raise ApiError("E-STATE", "確定済みの案件だけ確定を解除できます")
    now = datetime.now(UTC)
    latest.unconfirmed_by, latest.unconfirmed_at, latest.unconfirm_reason = user.id, now, reason
    case.status = "確認中"
    case.version += 1
    case.updated_at = now
    record_case_history(
        db,
        case_id=case.id,
        user_id=user.id,
        action_type="unconfirmed",
        before={"version_no": latest.version_no, "reason": reason},
    )
    db.flush()
    return UnconfirmOut(case=summarize(db, case))


XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


@router.get("/{case_id}/versions/latest/excel")
def latest_excel(case_id: uuid.UUID, user: AuthUser, db: Db) -> Response:
    """API-23。最新の版の Item List を 1 シート・13 列の .xlsx で返す（R-13-1〜R-13-4、N-11）。"""
    case = db.get(Case, case_id)
    if case is None:
        raise ApiError("E-NOT-FOUND")
    if case.status != "確定済み":
        raise ApiError("E-STATE", "確定済みの案件だけ出力できます")
    latest = db.scalar(
        select(CaseVersion)
        .where(CaseVersion.case_id == case.id)
        .order_by(CaseVersion.version_no.desc())
        .limit(1)
    )
    if latest is None:
        raise ApiError("E-STATE", "確定済みの案件だけ出力できます")
    content = build_workbook(latest.snapshot_data["rows"])
    name = excel_file_name(case.name, latest.version_no)
    fallback = f"ItemList_v{latest.version_no}.xlsx"  # RFC 5987 の filename* を読めない相手向け
    return Response(
        content=content,
        media_type=XLSX,
        headers={
            "Content-Disposition": (
                f"attachment; filename=\"{fallback}\"; filename*=UTF-8''{quote(name, safe='')}"
            )
        },
    )

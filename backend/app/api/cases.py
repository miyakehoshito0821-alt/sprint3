"""F-02 案件の登録と変更（API-05, API-08）、CaseSummary（07-api-ipo.md 共通の型）。"""

import re
import uuid
from datetime import UTC, date, datetime
from typing import Any

from fastapi import APIRouter
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.deps import AuthUser, Db
from app.api.errors import ApiError
from app.db.history import record_case_history
from app.db.models import Case, CaseVersion, ItemLine
from app.domain.case_metrics import deadline_badge, elapsed_minutes, to_jst_date, today_jst
from app.domain.due_date import compute_due_date

router = APIRouter(prefix="/api/v1/cases")

FORBIDDEN_NAME_CHARS = re.compile(r'[\\/:*?"<>|]')
DATE_PATTERN = re.compile(r"^\d{4}-\d{2}-\d{2}$")
EDITABLE_STATUSES = {"未実行", "確認中", "失敗"}  # R-02-7


class CaseSummary(BaseModel):
    id: uuid.UUID
    name: str
    received_date: date
    due_date: date
    status: str
    no_items: bool
    latest_version_no: int | None
    elapsed_minutes: int
    deadline_badge: str | None
    version: int


class CaseOut(BaseModel):
    case: CaseSummary


class CaseInput(BaseModel):
    """検証は validate_case_input で行い、規則ごとの文言を返す（S-02 / S-03 の入力の表）。"""

    name: str | None = None
    received_date: str | None = None


class CaseUpdateInput(CaseInput):
    version: int


def summarize(db: Session, case: Case, now: datetime | None = None) -> CaseSummary:
    moment = now or datetime.now(UTC)
    no_items = False
    if case.status == "確認中" and case.current_run_id is not None:
        lines = db.scalar(
            select(func.count()).select_from(ItemLine).where(ItemLine.run_id == case.current_run_id)
        )
        no_items = lines == 0
    latest_version_no = None
    if case.status == "確定済み":
        latest_version_no = db.scalar(
            select(func.max(CaseVersion.version_no)).where(CaseVersion.case_id == case.id)
        )
    confirmed_on = to_jst_date(case.first_confirmed_at) if case.first_confirmed_at else None
    return CaseSummary(
        id=case.id,
        name=case.name,
        received_date=case.received_date,
        due_date=case.due_date,
        status=case.status,
        no_items=no_items,
        latest_version_no=latest_version_no,
        elapsed_minutes=elapsed_minutes(case.created_at, case.first_confirmed_at, moment),
        deadline_badge=deadline_badge(case.due_date, confirmed_on, today_jst(moment)),
        version=case.version,
    )


def _validation(field: str, rule: str, message: str) -> ApiError:
    return ApiError("E-VALIDATION", message, [{"field": field, "rule": rule, "message": message}])


def validate_case_input(body: CaseInput) -> tuple[str, date]:
    """R-02-1, R-02-2, R-02-4。案件名は前後の空白を除いてから確かめる（07 API-05）。"""
    name = (body.name or "").strip()
    if not name:
        raise _validation("name", "R-02-1", "案件名を入力してください")
    if len(name) > 100:
        raise _validation("name", "R-02-1", "案件名は 100 文字までです")
    if FORBIDDEN_NAME_CHARS.search(name):
        raise _validation(
            "name", "R-02-2", '案件名に使えない記号が含まれています（\\ / : * ? " < > |）'
        )
    try:
        if not DATE_PATTERN.match(body.received_date or ""):
            raise ValueError
        received = date.fromisoformat(body.received_date or "")
    except ValueError:
        raise _validation("received_date", "R-02-4", "受領日を入力してください") from None
    return name, received


def _ensure_unique_name(db: Session, name: str, except_id: uuid.UUID | None = None) -> None:
    query = select(Case.id).where(Case.name == name)
    if except_id is not None:
        query = query.where(Case.id != except_id)
    if db.scalar(query) is not None:
        raise ApiError("E-DUPLICATE-NAME", "既に存在する案件名です")


def _snapshot(case: Case) -> dict[str, Any]:
    return {
        "name": case.name,
        "received_date": case.received_date.isoformat(),
        "due_date": case.due_date.isoformat(),
    }


def load_case_for_update(db: Session, case_id: uuid.UUID, version: int) -> Case:
    """楽観ロック（07 冒頭）。無い → E-NOT-FOUND、版が違う → E-STALE。

    行は更新のためにロックする。
    """
    case = db.scalar(select(Case).where(Case.id == case_id).with_for_update())
    if case is None:
        raise ApiError("E-NOT-FOUND")
    if case.version != version:
        raise ApiError("E-STALE")
    return case


@router.post("", status_code=201, response_model=CaseOut)
def create_case(body: CaseInput, user: AuthUser, db: Db) -> CaseOut:
    """API-05。"""
    name, received = validate_case_input(body)
    _ensure_unique_name(db, name)
    now = datetime.now(UTC)
    case = Case(
        id=uuid.uuid4(),
        name=name,
        received_date=received,
        due_date=compute_due_date(received),
        status="未実行",
        version=1,
        created_by=user.id,
        created_at=now,
        updated_at=now,
    )
    db.add(case)
    db.flush()
    record_case_history(
        db, case_id=case.id, user_id=user.id, action_type="case_created", after=_snapshot(case)
    )
    return CaseOut(case=summarize(db, case, now))


@router.patch("/{case_id}", response_model=CaseOut)
def update_case(case_id: uuid.UUID, body: CaseUpdateInput, user: AuthUser, db: Db) -> CaseOut:
    """API-08。"""
    name, received = validate_case_input(body)
    case = load_case_for_update(db, case_id, body.version)
    if case.status not in EDITABLE_STATUSES:
        raise ApiError("E-STATE", "実行中・確定済みの案件は案件情報を変更できません")
    _ensure_unique_name(db, name, except_id=case.id)
    before = _snapshot(case)
    case.name = name
    case.received_date = received
    case.due_date = compute_due_date(received)
    case.version += 1
    case.updated_at = datetime.now(UTC)
    db.flush()
    record_case_history(
        db,
        case_id=case.id,
        user_id=user.id,
        action_type="case_updated",
        before=before,
        after=_snapshot(case),
    )
    return CaseOut(case=summarize(db, case))

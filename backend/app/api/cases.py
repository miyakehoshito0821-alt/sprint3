"""F-02 案件の登録と変更（API-05, API-08）、F-15 案件の削除（API-07）、CaseSummary。"""

import re
import uuid
from datetime import UTC, date, datetime
from typing import Any

from fastapi import APIRouter, Request, Response
from pydantic import BaseModel
from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app.api.deps import AuthUser, Db
from app.api.errors import ApiError
from app.config import resolve_from_root
from app.db.history import record_case_history
from app.db.models import Case, CaseCustomer, CaseVersion, Document, ItemLine, Run
from app.domain.case_metrics import deadline_badge, elapsed_minutes, to_jst_date, today_jst
from app.domain.due_date import compute_due_date
from app.storage.documents import delete_case_directory, delete_document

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
    customer_names: list[str] | None = None  # API-05 は任意（省略は 0 件）


class CaseUpdateInput(CaseInput):
    version: int
    customer_names: list[str]  # API-08 は必須（その案件の顧客名を書き直す）


MAX_CUSTOMERS = 5


def validate_customer_names(names: list[str] | None) -> list[str]:
    """R-02-6。前後の空白を除き、空の要素は捨てる。5 件まで、1 件 100 文字まで。"""
    kept = [name.strip() for name in names or [] if name.strip()]
    if len(kept) > MAX_CUSTOMERS:
        raise _validation("customer_names", "R-02-6", "顧客名は 5 社までです")
    if any(len(name) > 100 for name in kept):
        raise _validation("customer_names", "R-02-6", "顧客名は 1 社 100 文字までです")
    return kept


def customer_names_of(db: Session, case_id: uuid.UUID) -> list[str]:
    return list(
        db.scalars(
            select(CaseCustomer.name)
            .where(CaseCustomer.case_id == case_id)
            .order_by(CaseCustomer.position)
        )
    )


def write_customer_names(db: Session, case_id: uuid.UUID, names: list[str]) -> None:
    """T-18 のその案件の行を消し、順番 1 から書き直す。"""
    db.execute(delete(CaseCustomer).where(CaseCustomer.case_id == case_id))
    for position, name in enumerate(names, start=1):
        db.add(CaseCustomer(id=uuid.uuid4(), case_id=case_id, position=position, name=name))
    db.flush()


def build_summary(
    case: Case, *, no_items: bool, latest_version_no: int | None, now: datetime
) -> CaseSummary:
    confirmed_on = to_jst_date(case.first_confirmed_at) if case.first_confirmed_at else None
    return CaseSummary(
        id=case.id,
        name=case.name,
        received_date=case.received_date,
        due_date=case.due_date,
        status=case.status,
        no_items=no_items,
        latest_version_no=latest_version_no,
        elapsed_minutes=elapsed_minutes(case.created_at, case.first_confirmed_at, now),
        deadline_badge=deadline_badge(case.due_date, confirmed_on, today_jst(now)),
        version=case.version,
    )


def summarize(db: Session, case: Case, now: datetime | None = None) -> CaseSummary:
    """1 件の CaseSummary（API-05, API-08 など）。"""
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
    return build_summary(
        case,
        no_items=no_items,
        latest_version_no=latest_version_no,
        now=now or datetime.now(UTC),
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


def _snapshot(case: Case, customer_names: list[str]) -> dict[str, Any]:
    return {
        "name": case.name,
        "received_date": case.received_date.isoformat(),
        "due_date": case.due_date.isoformat(),
        "customer_names": customer_names,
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


class CaseListOut(BaseModel):
    cases: list[CaseSummary]
    has_running: bool


@router.get("", response_model=CaseListOut)
def list_cases(user: AuthUser, db: Db) -> CaseListOut:
    """API-04。全件を回答期限の昇順で返す（R-04-1）。件数・版は 2 回の集計でまとめて読む。"""
    cases = db.scalars(select(Case).order_by(Case.due_date, Case.created_at)).all()
    run_ids = [c.current_run_id for c in cases if c.status == "確認中" and c.current_run_id]
    line_counts: dict[str, int] = {}
    if run_ids:
        line_rows = db.execute(
            select(ItemLine.run_id, func.count())
            .where(ItemLine.run_id.in_(run_ids))
            .group_by(ItemLine.run_id)
        ).all()
        line_counts = {run_id: count for run_id, count in line_rows}
    confirmed_ids = [c.id for c in cases if c.status == "確定済み"]
    latest: dict[uuid.UUID, int] = {}
    if confirmed_ids:
        version_rows = db.execute(
            select(CaseVersion.case_id, func.max(CaseVersion.version_no))
            .where(CaseVersion.case_id.in_(confirmed_ids))
            .group_by(CaseVersion.case_id)
        ).all()
        latest = {case_id: version_no for case_id, version_no in version_rows}
    now = datetime.now(UTC)
    summaries = [
        build_summary(
            case,
            no_items=(
                case.status == "確認中"
                and case.current_run_id is not None
                and line_counts.get(case.current_run_id, 0) == 0
            ),
            latest_version_no=latest.get(case.id),
            now=now,
        )
        for case in cases
    ]
    return CaseListOut(cases=summaries, has_running=any(c.status == "実行中" for c in cases))


@router.post("", status_code=201, response_model=CaseOut)
def create_case(body: CaseInput, user: AuthUser, db: Db) -> CaseOut:
    """API-05。"""
    name, received = validate_case_input(body)
    customer_names = validate_customer_names(body.customer_names)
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
    write_customer_names(db, case.id, customer_names)
    record_case_history(
        db,
        case_id=case.id,
        user_id=user.id,
        action_type="case_created",
        after=_snapshot(case, customer_names),
    )
    return CaseOut(case=summarize(db, case, now))


@router.patch("/{case_id}", response_model=CaseOut)
def update_case(case_id: uuid.UUID, body: CaseUpdateInput, user: AuthUser, db: Db) -> CaseOut:
    """API-08。"""
    name, received = validate_case_input(body)
    customer_names = validate_customer_names(body.customer_names)
    case = load_case_for_update(db, case_id, body.version)
    if case.status not in EDITABLE_STATUSES:
        raise ApiError("E-STATE", "実行中・確定済みの案件は案件情報を変更できません")
    _ensure_unique_name(db, name, except_id=case.id)
    before = _snapshot(case, customer_names_of(db, case.id))
    case.name = name
    case.received_date = received
    case.due_date = compute_due_date(received)
    case.version += 1
    case.updated_at = datetime.now(UTC)
    db.flush()
    write_customer_names(db, case.id, customer_names)  # 再実行は要らない（R-02-6）
    record_case_history(
        db,
        case_id=case.id,
        user_id=user.id,
        action_type="case_updated",
        before=before,
        after=_snapshot(case, customer_names),
    )
    return CaseOut(case=summarize(db, case))


@router.delete("/{case_id}", status_code=204, response_class=Response)
def delete_case(case_id: uuid.UUID, request: Request, user: AuthUser, db: Db) -> Response:
    """API-07。ファイルを先に消し、そのあとで行を消す（T-04〜T-15 は CASCADE。R-15-2）。

    ファイルの削除が途中で失敗すると行は残り、もう一度の削除で続きを消せる。
    """
    case = db.scalar(select(Case).where(Case.id == case_id).with_for_update())
    if case is None:
        raise ApiError("E-NOT-FOUND")
    if case.status == "実行中":  # R-15-3
        raise ApiError("E-STATE", "実行中の案件は削除できません")
    documents = db.scalars(select(Document.storage_path).where(Document.case_id == case.id))
    traces = db.scalars(select(Run.trace_path).where(Run.case_id == case.id))
    for path in [*documents, *traces]:
        delete_document(resolve_from_root(path))
    delete_case_directory(
        resolve_from_root(request.app.state.settings["DOCUMENT_STORAGE_DIR"]), case.id
    )
    db.execute(delete(Case).where(Case.id == case.id))
    return Response(status_code=204)

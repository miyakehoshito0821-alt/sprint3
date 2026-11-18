"""API-06 案件の詳細（07-api-ipo.md）。"""

import uuid
from datetime import datetime

from fastapi import APIRouter
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import aliased

from app.api.cases import customer_names_of
from app.api.deps import AuthUser, Db
from app.api.documents import CaseWithRerun, DocumentView, case_with_rerun, document_views
from app.api.errors import ApiError
from app.db.models import Case, CaseVersion, Run, User

router = APIRouter(prefix="/api/v1/cases")


class RunDetail(BaseModel):
    id: str
    status: str
    phase: str
    docs_done: int
    docs_total: int
    line_count: int
    warn_count: int
    check_count: int
    auto_fixed_count: int
    refine_rounds: int
    failure_code: str | None
    failure_detail: str | None
    started_at: datetime
    finished_at: datetime | None


class RunHistory(BaseModel):
    id: str
    status: str
    phase: str
    started_at: datetime
    finished_at: datetime | None
    failure_code: str | None
    failure_detail: str | None


class VersionHistory(BaseModel):
    version_no: int
    confirmed_at: datetime
    confirmed_by_name: str
    unconfirmed_at: datetime | None
    unconfirmed_by_name: str | None
    unconfirm_reason: str | None


class CaseDetailOut(BaseModel):
    case: CaseWithRerun
    documents: list[DocumentView]
    current_run: RunDetail | None
    runs: list[RunHistory]
    customer_names: list[str]
    versions: list[VersionHistory]


@router.get("/{case_id}", response_model=CaseDetailOut)
def case_detail(case_id: uuid.UUID, user: AuthUser, db: Db) -> CaseDetailOut:
    case = db.get(Case, case_id)
    if case is None:
        raise ApiError("E-NOT-FOUND")
    runs = db.scalars(
        select(Run).where(Run.case_id == case.id).order_by(Run.started_at.desc())
    ).all()
    confirmer, unconfirmer = aliased(User), aliased(User)
    version_rows = db.execute(
        select(CaseVersion, confirmer.display_name, unconfirmer.display_name)
        .join(confirmer, confirmer.id == CaseVersion.confirmed_by)
        .outerjoin(unconfirmer, unconfirmer.id == CaseVersion.unconfirmed_by)
        .where(CaseVersion.case_id == case.id)
        .order_by(CaseVersion.version_no)
    ).all()
    return CaseDetailOut(
        case=case_with_rerun(db, case),
        documents=document_views(db, case.id),
        current_run=RunDetail.model_validate(runs[0], from_attributes=True) if runs else None,
        runs=[RunHistory.model_validate(run, from_attributes=True) for run in runs],
        customer_names=customer_names_of(db, case.id),
        versions=[
            VersionHistory(
                version_no=version.version_no,
                confirmed_at=version.confirmed_at,
                confirmed_by_name=confirmed_by,
                unconfirmed_at=version.unconfirmed_at,
                unconfirmed_by_name=unconfirmed_by,
                unconfirm_reason=version.unconfirm_reason,
            )
            for version, confirmed_by, unconfirmed_by in version_rows
        ],
    )

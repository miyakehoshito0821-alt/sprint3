"""API-24 月次集計（07-api-ipo.md）。"""

from fastapi import APIRouter
from pydantic import BaseModel
from sqlalchemy import select

from app.api.deps import AuthUser, Db
from app.db.models import Case
from app.domain.monthly_stats import CaseRecord, monthly_stats

router = APIRouter(prefix="/api/v1/stats")


class MonthOut(BaseModel):
    month: str
    case_count: int
    confirmed_count: int
    avg_minutes: int | None
    on_time_rate: int | None
    target_met: bool | None


class MonthlyOut(BaseModel):
    months: list[MonthOut]


@router.get("/monthly", response_model=MonthlyOut)
def monthly(user: AuthUser, db: Db) -> MonthlyOut:
    """削除した案件は T-03 に残らないので、数えない（R-16-5）。"""
    records = [
        CaseRecord(
            received_date=case.received_date,
            created_at=case.created_at,
            first_confirmed_at=case.first_confirmed_at,
            due_date=case.due_date,
        )
        for case in db.scalars(select(Case))
    ]
    return MonthlyOut(months=[MonthOut(**row.__dict__) for row in monthly_stats(records)])

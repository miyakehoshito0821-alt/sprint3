"""月次集計（R-16-1〜R-16-5、API-24、ADR-001）。保存せず、その場で計算する。"""

from collections import defaultdict
from dataclasses import dataclass
from datetime import date, datetime
from decimal import ROUND_HALF_UP, Decimal

from app.domain.case_metrics import deadline_badge, to_jst_date

TARGET_RATE = 95  # 期限遵守率の目標（%）


@dataclass(frozen=True)
class CaseRecord:
    received_date: date
    created_at: datetime
    first_confirmed_at: datetime | None
    due_date: date


@dataclass(frozen=True)
class MonthRow:
    month: str
    case_count: int
    confirmed_count: int
    avg_minutes: int | None
    on_time_rate: int | None
    target_met: bool | None


def _round(value: Decimal) -> int:
    """四捨五入（0.5 は切り上げ）。"""
    return int(value.quantize(Decimal("1"), rounding=ROUND_HALF_UP))


def monthly_stats(cases: list[CaseRecord]) -> list[MonthRow]:
    """受領日の月ごとに数え（R-16-1, R-16-2）、新しい月から並べる。

    削除した案件は渡さない（R-16-5）。
    """
    by_month: dict[str, list[CaseRecord]] = defaultdict(list)
    for case in cases:
        by_month[case.received_date.strftime("%Y-%m")].append(case)
    rows = []
    for month in sorted(by_month, reverse=True):
        group = by_month[month]
        confirmed = [c for c in group if c.first_confirmed_at is not None]
        avg = rate = None
        met = None
        if confirmed:
            seconds = sum(
                (c.first_confirmed_at - c.created_at).total_seconds()
                for c in confirmed
                if c.first_confirmed_at is not None
            )
            avg = _round(Decimal(str(seconds)) / 60 / len(confirmed))  # R-16-3
            on_time = sum(
                deadline_badge(c.due_date, to_jst_date(c.first_confirmed_at), c.due_date)
                == "期限内"
                for c in confirmed
                if c.first_confirmed_at is not None
            )
            rate = _round(Decimal(on_time) * 100 / len(confirmed))  # R-16-4
            met = rate >= TARGET_RATE
        rows.append(
            MonthRow(
                month=month,
                case_count=len(group),
                confirmed_count=len(confirmed),
                avg_minutes=avg,
                on_time_rate=rate,
                target_met=met,
            )
        )
    return rows

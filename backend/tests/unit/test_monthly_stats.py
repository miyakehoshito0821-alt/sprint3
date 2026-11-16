"""月次集計（R-16-1〜R-16-5、API-24）。TC-134。"""

from datetime import UTC, date, datetime, timedelta

from app.domain.monthly_stats import CaseRecord, MonthRow, monthly_stats

CREATED = datetime(2026, 10, 1, 0, 0, tzinfo=UTC)  # 日本時間 10/1 9:00


def record(received: date, minutes: int | None, due: date = date(2026, 10, 10)) -> CaseRecord:
    confirmed = CREATED + timedelta(minutes=minutes) if minutes is not None else None
    return CaseRecord(
        received_date=received, created_at=CREATED, first_confirmed_at=confirmed, due_date=due
    )


def test_tc134_counts_confirmed_average_and_on_time_rate_for_a_month() -> None:
    rows = monthly_stats(
        [
            record(date(2026, 10, 5), 60),
            record(date(2026, 10, 6), 90),
            record(date(2026, 10, 7), 120, due=date(2026, 9, 30)),  # 確定日が期限より後
            record(date(2026, 10, 8), None),
        ]
    )

    assert rows == [
        MonthRow(
            month="2026-10",
            case_count=4,
            confirmed_count=3,
            avg_minutes=90,
            on_time_rate=67,  # 2 / 3 を四捨五入
            target_met=False,
        )
    ]


def test_tc134_months_are_by_received_date_newest_first() -> None:
    rows = monthly_stats(
        [
            record(date(2026, 9, 30), 30),
            record(date(2026, 11, 1), None),
            record(date(2026, 10, 1), 30),
        ]
    )

    assert [row.month for row in rows] == ["2026-11", "2026-10", "2026-09"]


def test_tc134_a_month_without_confirmed_cases_has_no_average_or_rate() -> None:
    [row] = monthly_stats([record(date(2026, 11, 2), None)])

    assert (row.case_count, row.confirmed_count) == (1, 0)
    assert (row.avg_minutes, row.on_time_rate, row.target_met) == (None, None, None)


def test_tc134_95_percent_meets_the_target_and_halves_round_up() -> None:
    on_time = [record(date(2026, 10, 1), 10) for _ in range(19)]
    late = [record(date(2026, 10, 1), 10, due=date(2026, 9, 1))]

    [row] = monthly_stats(on_time + late)
    [half] = monthly_stats([record(date(2026, 10, 1), 1), record(date(2026, 10, 1), 2)])

    assert (row.on_time_rate, row.target_met) == (95, True)
    assert half.avg_minutes == 2  # 1.5 分は 2 分（四捨五入）


def test_tc134_no_cases_gives_no_months() -> None:
    assert monthly_stats([]) == []

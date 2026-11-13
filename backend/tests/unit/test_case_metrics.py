"""TC-124 期限内・期限超過（R-04-7）、TC-125 経過時間（R-04-6）。"""

from datetime import UTC, date, datetime

import pytest

from app.domain.case_metrics import deadline_badge, elapsed_minutes


@pytest.mark.parametrize(
    ("first_confirmed_on", "today", "badge"),
    [
        (date(2026, 11, 12), date(2026, 11, 20), "期限内"),
        (date(2026, 11, 13), date(2026, 11, 20), "期限超過"),
        (None, date(2026, 11, 13), "期限超過"),
        (None, date(2026, 11, 12), None),
    ],
)
def test_tc124_deadline_badge(
    first_confirmed_on: date | None, today: date, badge: str | None
) -> None:
    assert deadline_badge(date(2026, 11, 12), first_confirmed_on, today) == badge


def test_tc125_elapsed_minutes_until_first_confirmation_or_now() -> None:
    created = datetime(2026, 11, 12, 1, 0, tzinfo=UTC)
    assert elapsed_minutes(created, datetime(2026, 11, 12, 2, 30, tzinfo=UTC), now=None) == 90
    assert elapsed_minutes(created, None, now=datetime(2026, 11, 12, 1, 45, tzinfo=UTC)) == 45

"""TC-007 / TC-123 回答期限の計算（R-02-5）。"""

from datetime import date

import pytest

from app.domain.due_date import compute_due_date


@pytest.mark.parametrize(
    ("received", "due"),
    [
        (date(2026, 11, 9), date(2026, 11, 12)),  # 月 → 木
        (date(2026, 11, 13), date(2026, 11, 18)),  # 金 → 翌週水
        (date(2026, 11, 14), date(2026, 11, 18)),  # 土 → 翌週水
        (date(2026, 11, 15), date(2026, 11, 18)),  # 日 → 水
        (date(2026, 11, 11), date(2026, 11, 16)),  # 水 → 翌週月
    ],
)
def test_tc007_tc123_due_date_is_the_third_weekday_after_the_received_date(
    received: date, due: date
) -> None:
    assert compute_due_date(received) == due

"""案件一覧の経過時間と期限の表示（R-04-6, R-04-7）。保存せず、その場で計算する（06 T-03）。"""

from datetime import UTC, date, datetime
from zoneinfo import ZoneInfo

JST = ZoneInfo("Asia/Tokyo")


def today_jst(now: datetime | None = None) -> date:
    """「今日」は日本時間の日付（06-data-model.md 冒頭の時刻）。"""
    return (now or datetime.now(UTC)).astimezone(JST).date()


def to_jst_date(moment: datetime) -> date:
    return moment.astimezone(JST).date()


def elapsed_minutes(
    created_at: datetime, first_confirmed_at: datetime | None, now: datetime | None
) -> int:
    """R-04-6: 作成日時から初回の確定日時まで。未確定なら現在まで。"""
    end = first_confirmed_at or now or datetime.now(UTC)
    return max(0, int((end - created_at).total_seconds() // 60))


def deadline_badge(due_date: date, first_confirmed_on: date | None, today: date) -> str | None:
    """R-04-7: 初回の確定日が回答期限以前なら期限内、後なら期限超過。

    未確定なら、今日が回答期限を過ぎていれば期限超過、過ぎていなければ表示しない。
    """
    if first_confirmed_on is not None:
        return "期限内" if first_confirmed_on <= due_date else "期限超過"
    return "期限超過" if today > due_date else None

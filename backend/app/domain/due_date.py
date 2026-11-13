from datetime import date, timedelta


def compute_due_date(received_on: date) -> date:
    """R-02-5: 受領日の翌日から数えて、土日を除いた 3 日目。祝日は考えない。"""
    day, counted = received_on, 0
    while counted < 3:
        day += timedelta(days=1)
        if day.weekday() < 5:  # 月〜金
            counted += 1
    return day

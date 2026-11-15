"""TOOL-08 納期を正規化する（03-agent.md、R-05-5）。計算だけで副作用は無い。

日付の指定は `YYYY-MM-DD`、受注後の期間の指定は `ARO {n} weeks` にする。
それ以外（月数・四半期・「至急」など）は推測で埋めず、null と理由を返す（R-05-13）。
"""

import re
from datetime import date
from typing import Any

FAILED = "納期の表記を日付か受注後の週数に読み替えられません"
MONTHS = [
    "january",
    "february",
    "march",
    "april",
    "may",
    "june",
    "july",
    "august",
    "september",
    "october",
    "november",
    "december",
]
_ARO = r"A\.?R\.?O\.?"
_WEEKS = r"(?:weeks?|wks?)"
_WEEK_PATTERNS = [
    re.compile(r"受注後\s*(\d+)\s*週"),
    re.compile(rf"{_ARO}\s*(\d+)\s*{_WEEKS}", re.IGNORECASE),
    re.compile(rf"(\d+)\s*{_WEEKS}\s*(?:{_ARO}|after\s+(?:receipt\s+of\s+)?order)", re.IGNORECASE),
]
_NUMERIC_DATES = [
    re.compile(r"(\d{4})[/-](\d{1,2})[/-](\d{1,2})"),
    re.compile(r"(\d{4})年\s*(\d{1,2})月\s*(\d{1,2})日"),
]
_DAY_MONTH_YEAR = re.compile(r"\b(\d{1,2})\s+([A-Za-z]{3,9})\.?,?\s+(\d{4})\b")
_MONTH_DAY_YEAR = re.compile(r"\b([A-Za-z]{3,9})\.?\s+(\d{1,2}),?\s+(\d{4})\b")


def _month(name: str) -> int | None:
    lowered = name.lower()
    for number, month in enumerate(MONTHS, start=1):
        if month.startswith(lowered):
            return number
    return None


def _date(year: str, month: int | None, day: str) -> str | None:
    if month is None:
        return None
    try:
        return date(int(year), month, int(day)).isoformat()
    except ValueError:
        return None


def _find_date(text: str) -> str | None:
    for pattern in _NUMERIC_DATES:
        for year, month, day in pattern.findall(text):
            if found := _date(year, int(month), day):
                return found
    for day, name, year in _DAY_MONTH_YEAR.findall(text):
        if found := _date(year, _month(name), day):
            return found
    for name, day, year in _MONTH_DAY_YEAR.findall(text):
        if found := _date(year, _month(name), day):
            return found
    return None


def normalize_delivery(text: str) -> dict[str, Any]:
    for pattern in _WEEK_PATTERNS:
        match = pattern.search(text)
        if match and int(match.group(1)) > 0:
            return {
                "normalized": f"ARO {int(match.group(1))} weeks",
                "reason": "受注後の期間の指定",
            }
    found = _find_date(text)
    if found:
        return {"normalized": found, "reason": "日付の指定"}
    return {"normalized": None, "reason": FAILED}

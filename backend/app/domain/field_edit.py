"""項目の手修正の入力の決まり（R-10-4、API-17 の Input）。"""

import re

MAX_VALUE_LENGTH = 200
MM_FIELDS = frozenset({"od", "wt"})
MM_PATTERN = re.compile(r"^\d{1,5}(\.\d{1,2})?$")
MM_MESSAGE = "外径・肉厚は mm の数字で入力してください（小数第 2 位まで）"
LENGTH_MESSAGE = "入力の内容を確かめてください"  # 長さの文言は 04 に無いので共通の文言（07 冒頭）


def normalize_value(value: str | None) -> str | None:
    """前後の空白を除く。空の文字列は空欄（null）にする。"""
    if value is None:
        return None
    stripped = value.strip()
    return stripped or None


def value_error(field_name: str, value: str | None) -> str | None:
    """入力の規則に反していれば、その文言。外径・肉厚の空欄は許す（空欄の警告になる）。"""
    if value is None:
        return None
    if len(value) > MAX_VALUE_LENGTH:
        return LENGTH_MESSAGE
    if field_name in MM_FIELDS and not MM_PATTERN.match(value):
        return MM_MESSAGE
    return None

"""TOOL-07 単位を換算する（03-agent.md、R-05-2, R-05-3）。計算だけで副作用は無い。

外径・肉厚・固定長の長さを mm の数字の文字列（小数第 2 位まで、四捨五入）にする。
長さの SRL・DRL は記号のまま、それ以外の数値でない表記は換算せず unparsed として返す。
"""

import re
from decimal import ROUND_HALF_UP, Decimal
from typing import Any, Literal

Unit = Literal["inch", "mm", "m", "ft"]
Kind = Literal["od", "wt", "len"]

TO_MM = {"inch": Decimal("25.4"), "mm": Decimal(1), "m": Decimal(1000), "ft": Decimal("304.8")}
LENGTH_SYMBOLS = {"SRL", "DRL"}
_NUMBER = re.compile(r"^\d+(?:\.\d+)?$")
_UNIT_MARK = {
    "inch": re.compile(r'\s*(?:"|in\.?|inch(?:es)?)$', re.IGNORECASE),
    "mm": re.compile(r"\s*mm$", re.IGNORECASE),
    "m": re.compile(r"\s*m$", re.IGNORECASE),
    "ft": re.compile(r"\s*(?:'|ft\.?|feet)$", re.IGNORECASE),
}


def _original(number: str, unit: str) -> str:
    return f'{number}"' if unit == "inch" else f"{number} {unit}"


def convert_unit(value: str, unit: str, kind: str) -> dict[str, Any]:
    if unit not in TO_MM:
        raise ValueError(f"unknown unit: {unit}")
    text = value.strip()
    if kind == "len" and text.upper() in LENGTH_SYMBOLS:
        return {"mm": None, "original": text, "symbol": True}
    number = _UNIT_MARK[unit].sub("", text)
    if not _NUMBER.match(number) or Decimal(number) <= 0:
        return {"mm": None, "original": text, "symbol": False, "unparsed": True}
    mm = (Decimal(number) * TO_MM[unit]).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    return {"mm": str(mm), "original": _original(number, unit)}

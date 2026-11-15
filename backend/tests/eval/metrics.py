"""評価・実API の数え方。

09-verification.md 冒頭の「一致率の数え方」、AC-05-1, AC-05-2, AC-05-8, AC-07-1。
"""

from decimal import Decimal, InvalidOperation
from typing import Any

REQUIRED = ("od", "wt", "grade", "qty", "deliv")
PRODUCT_TOOLS = "mcp__salt__"


def _number(value: Any) -> Decimal | None:
    try:
        return Decimal(str(value).strip())
    except InvalidOperation, ValueError:
        return None


def _same(item: str, expected: dict[str, Any], actual: dict[str, Any]) -> bool:
    want, got = expected.get(item), actual.get(item)
    if want is None or got is None:
        return want is None and got is None  # 空欄は、正解も空欄のときだけ一致
    if item in ("od", "wt"):
        return _number(want) is not None and _number(want) == _number(got)
    if item == "qty":
        same_unit = (expected.get("unit") or "") == (actual.get("unit") or "")
        return same_unit and _number(want) is not None and _number(want) == _number(got)
    if item == "grade":
        return str(want).strip().casefold() == str(got).strip().casefold()
    return str(want).strip() == str(got).strip()  # 納期は正規化した文字列


def match_rate(expected: list[dict[str, Any]], actual: list[dict[str, Any]]) -> float:
    """No の順に対応させ、必須 5 項目の一致した数 ÷（正解の行数 × 5）。足りない行は全項目不一致。"""
    if not expected:
        return 1.0
    matched = sum(
        _same(item, want, actual[index])
        for index, want in enumerate(expected)
        if index < len(actual)
        for item in REQUIRED
    )
    return matched / (len(expected) * len(REQUIRED))


def citation_rate(lines: list[dict[str, Any]]) -> float:
    """引用元が 1 つ以上ある品目行の割合（N-06）。"""
    if not lines:
        return 1.0
    return sum(line["citations"] > 0 for line in lines) / len(lines)


def external_calls(trace: list[dict[str, Any]]) -> list[str]:
    """このプロダクトの独自ツール以外の呼び出し（組み込みツール・Web 検索・ほかの MCP）。N-08。"""
    return [
        r["tool"]
        for r in trace
        if r.get("kind") == "tool_call" and not str(r.get("tool", "")).startswith(PRODUCT_TOOLS)
    ]


def refine_rounds_called(trace: list[dict[str, Any]]) -> int:
    """自己修正の巡回の数（TOOL-14 の呼び出し）。AC-07-1。"""
    return sum(
        1
        for r in trace
        if r.get("kind") == "tool_call" and str(r.get("tool", "")).endswith("__refine_once")
    )

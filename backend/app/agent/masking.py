"""伏せ字（F-18、R-18-1〜R-18-4、03-agent.md Part 2「伏せ字と修正の例」、ADR-011）。

- 顧客名: その案件の顧客名（T-18 の順番）を、大文字と小文字・全角と半角を区別しない部分一致で探し、
  `[CLIENT_A]`〜`[CLIENT_E]` に置き換える
- 価格: 通貨の記号か単位がついた数値と、.xlsx の価格の列のセルの値を `[PRICE_1]`… に置き換える
  （その実行で見つけた順。同じ値には同じ番号）。記号の無い数値は伏せない
- 修正の例: 例の元の案件の顧客名と価格を `[CLIENT_EXAMPLE]`・`[PRICE_EXAMPLE]` に
  置き換える（戻さない）

対応表は実行のあいだだけメモリに持ち、保存しない（R-18-4）。
"""

import json
import re
import unicodedata
from collections.abc import Callable, Iterable
from typing import Any

CLIENT_LETTERS = "ABCDE"
# 桁数に上限を付け、数字の並びの途中からは照合を始めない（長い数字の並びで二乗の時間にしない）
_NUMBER = r"\d{1,3}(?:,\d{3})+(?:\.\d{1,6})?|\d{1,15}(?:\.\d{1,6})?"
_PREFIX = r"(?:US\$|USD|JPY|EUR|[¥￥$＄€])"
_SUFFIX = r"(?:円|JPY|USD|EUR)"
PRICE = re.compile(
    rf"(?<![A-Za-z]){_PREFIX}\s?(?:{_NUMBER})"
    rf"|(?<![\d.,])(?:{_NUMBER})\s?{_SUFFIX}(?![A-Za-z])"
)
TOKEN = re.compile(r"\[(?:CLIENT_[A-E]|PRICE_\d+)\]")
_ANY_TOKEN = re.compile(r"\[(?:CLIENT_[A-E]|CLIENT_EXAMPLE|PRICE_\d+|PRICE_EXAMPLE)\]")
PRICE_HEADERS = ("単価", "金額", "価格", "unit price", "price", "amount", "total")
_COLUMN = re.compile(r"^([A-Z]+)(\d+)$")


def _normalize(text: str) -> tuple[str, list[int]]:
    """全角と半角・大文字と小文字をそろえた文字列と、その各文字の元の位置。"""
    chars: list[str] = []
    positions: list[int] = []
    for index, char in enumerate(text):
        for normalized in unicodedata.normalize("NFKC", char).casefold():
            chars.append(normalized)
            positions.append(index)
    return "".join(chars), positions


def _spans(
    text: str, name: str, normalized: tuple[str, list[int]] | None = None
) -> list[tuple[int, int]]:
    """text の中の name の出現（元の位置）。重ならないものを前から。"""
    needle, _ = _normalize(name.strip())
    if not needle:
        return []
    haystack, positions = normalized or _normalize(text)
    spans: list[tuple[int, int]] = []
    start = haystack.find(needle)
    while start >= 0:
        end = start + len(needle)
        spans.append((positions[start], positions[end - 1] + 1))
        start = haystack.find(needle, end)
    return spans


def _replace_names(text: str, names: Iterable[tuple[str, str]]) -> str:
    """(顧客名, 記号) の出現を元の文から一度に集め、重ならないものを 1 回で置き換える。

    重なるときは前にあるもの、同じ位置なら長い名前を採る。すでにある伏せ字の中は探さない
    （短い名前が伏せ字の中の文字を置き換えて、戻せなくならないように）。
    """
    pairs = list(names)
    if not pairs:
        return text
    normalized = _normalize(text)
    taken = [(m.start(), m.end()) for m in _ANY_TOKEN.finditer(text)]
    found = sorted(
        (
            (start, end, token)
            for name, token in pairs
            for start, end in _spans(text, name, normalized)
        ),
        key=lambda span: (span[0], -(span[1] - span[0])),
    )
    parts: list[str] = []
    cursor = 0
    for start, end, token in found:
        if start < cursor or any(start < t_end and t_start < end for t_start, t_end in taken):
            continue
        parts += [text[cursor:start], token]
        cursor = end
    parts.append(text[cursor:])
    return "".join(parts)


def _is_price_header(value: str) -> bool:
    normalized, _ = _normalize(value)
    return any(word in normalized for word in PRICE_HEADERS)


def _walk(value: Any, mask: Callable[[str], str]) -> Any:
    if isinstance(value, str):
        return mask(value)
    if isinstance(value, list):
        return [_walk(item, mask) for item in value]
    if isinstance(value, tuple):
        return tuple(_walk(item, mask) for item in value)
    if isinstance(value, dict):
        return {key: _walk(item, mask) for key, item in value.items()}
    return value


class Masker:
    """その実行の伏せ字の対応表。"""

    def __init__(self, customer_names: list[str]) -> None:
        self.clients = [
            (name, f"[CLIENT_{CLIENT_LETTERS[index]}]")
            for index, name in enumerate(customer_names[: len(CLIENT_LETTERS)])
        ]
        self.originals: dict[str, str] = {token: name for name, token in self.clients}
        self.price_tokens: dict[str, str] = {}

    def _price_token(self, original: str) -> str:
        token = self.price_tokens.get(original)
        if token is None:
            token = f"[PRICE_{len(self.price_tokens) + 1}]"
            self.price_tokens[original] = token
            self.originals[token] = original
        return token

    def mask(self, text: str) -> str:
        text = _replace_names(text, self.clients)
        return PRICE.sub(lambda match: self._price_token(match.group(0)), text)

    def mask_json(self, value: Any) -> Any:
        return _walk(value, self.mask)

    @staticmethod
    def price_columns(cells: Iterable[dict[str, Any]]) -> set[tuple[str, str]]:
        """.xlsx の見出しに価格の言葉を含む列（シート名, 列の記号）。

        見出しの行は、シートごとに価格の言葉（数字を含まない）が最初に出た行とする。
        表の下の「TOTAL」の集計行のような、見出しの行より下のセルでは列を決めない。
        """
        headers: dict[str, list[tuple[int, str]]] = {}
        for cell in cells:
            match = _COLUMN.match(str(cell.get("address", "")))
            value = cell.get("value")
            if (
                match
                and isinstance(value, str)
                and not any(char.isdigit() for char in value)
                and _is_price_header(value)
            ):
                headers.setdefault(str(cell.get("sheet")), []).append(
                    (int(match.group(2)), match.group(1))
                )
        columns: set[tuple[str, str]] = set()
        for sheet, found in headers.items():
            header_row = min(row for row, _ in found)
            columns |= {(sheet, column) for row, column in found if row == header_row}
        return columns

    def mask_cell(self, cell: dict[str, Any], columns: set[tuple[str, str]]) -> dict[str, Any]:
        """価格の列のセルは値ごと伏せる（見出しのセルは残す）。それ以外は文字の規則で伏せる。"""
        value = cell.get("value")
        match = _COLUMN.match(str(cell.get("address", "")))
        in_price_column = match is not None and (str(cell.get("sheet")), match.group(1)) in columns
        if (
            in_price_column
            and isinstance(value, str)
            and any(char.isdigit() for char in value)
            and not _is_price_header(value)
        ):
            return {**cell, "value": self._price_token(value.strip())}
        masked: dict[str, Any] = self.mask_json(cell)
        return masked

    def contains_raw(self, text: str) -> bool:
        """伏せる前の顧客名か、通貨の記号つきの数値があるか（GR-13）。"""
        if any(_spans(text, name) for name, _ in self.clients):
            return True
        return PRICE.search(text) is not None

    def restore(self, text: str) -> str:
        """対応表にある記号を元の値に戻す。無い記号はそのまま（R-18-4）。"""
        return TOKEN.sub(lambda match: self.originals.get(match.group(0), match.group(0)), text)

    def restore_json(self, value: Any) -> Any:
        return _walk(value, self.restore)


class ExampleMasker:
    """修正の例の伏せ字。例の元の案件の顧客名と価格を、番号の無い記号にする（戻さない）。"""

    def __init__(self, customer_names: list[str]) -> None:
        self.clients = [(name, "[CLIENT_EXAMPLE]") for name in customer_names]

    def mask(self, text: str) -> str:
        return PRICE.sub("[PRICE_EXAMPLE]", _replace_names(text, self.clients))

    def mask_json(self, value: Any) -> Any:
        return _walk(value, self.mask)


class ToolOutputMasker:
    """自前のツールの戻り値（MCP の content）を、形を変えずに伏せる（GR-12）。

    文字の部分は伏せ字にし、JSON の文は読んで値ごとに伏せてから書き戻す。
    .xlsx（read_xlsx）は、その書類の見出しで決まる価格の列のセルを値ごと伏せる。
    ページの画像は伏せない（R-18-3）。
    """

    def __init__(self, masker: Masker, xlsx_price_columns: Callable[[str], set[tuple[str, str]]]):
        self.masker = masker
        self.xlsx_price_columns = xlsx_price_columns

    def mask(self, tool_name: str, tool_input: dict[str, Any], output: Any) -> Any:
        columns: set[tuple[str, str]] = set()
        if tool_name.endswith("__read_xlsx") and isinstance(tool_input.get("doc_id"), str):
            columns = self.xlsx_price_columns(tool_input["doc_id"])
        return self._value(output, columns)

    def _value(self, value: Any, columns: set[tuple[str, str]]) -> Any:
        if isinstance(value, dict):
            if value.get("type") == "image":
                return value
            if isinstance(value.get("cells"), list):
                return {
                    **{k: self._value(v, columns) for k, v in value.items() if k != "cells"},
                    "cells": [
                        self.masker.mask_cell(cell, columns)
                        if isinstance(cell, dict)
                        else self._value(cell, columns)
                        for cell in value["cells"]
                    ],
                }
            return {key: self._value(item, columns) for key, item in value.items()}
        if isinstance(value, list):
            return [self._value(item, columns) for item in value]
        if isinstance(value, str):
            return self._text(value, columns)
        return value

    def _text(self, text: str, columns: set[tuple[str, str]]) -> str:
        stripped = text.lstrip()
        if stripped[:1] in ("{", "["):
            try:
                parsed = json.loads(text)
            except json.JSONDecodeError:
                return self.masker.mask(text)
            return json.dumps(self._value(parsed, columns), ensure_ascii=False)
        return self.masker.mask(text)

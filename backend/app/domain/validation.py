"""仕様の検証（R-06-1〜R-06-7、ADR-004）。TOOL-09 の判定とまとめ、TOOL-06 の規格表の引き方。

LLM を使わない決まった規則なので、同じ入力からは同じ判定が出る（R-06-5）。データベースには触れない。
理由の文言は 04-screens.md S-04 の判定の理由の表のとおり。

1 つの項目に複数の規則が当たるときは、警告を要確認より優先し、
同じ重さなら RULE_ORDER の順で先のもの。
"""

import copy
import re
from collections import defaultdict
from dataclasses import dataclass, field, replace
from decimal import Decimal, InvalidOperation
from typing import Any

FIELDS = ("desc", "std", "grade", "od", "wt", "len", "end", "qty", "unit", "deliv", "rem")
REQUIRED = frozenset({"od", "wt", "grade", "qty", "deliv"})  # R-06-1 (a)
LABELS = {  # S-04.E-10 の列名
    "desc": "品名",
    "std": "規格",
    "grade": "グレード",
    "od": "外径 (mm)",
    "wt": "肉厚 (mm)",
    "len": "長さ",
    "end": "端部",
    "qty": "数量",
    "unit": "単位",
    "deliv": "納期",
    "rem": "備考",
}
NUMERIC_FIELDS = frozenset({"od", "wt", "len", "qty"})
LENGTH_SYMBOLS = frozenset({"SRL", "DRL"})
RULE_ORDER = ("d", "unreadable", "a", "b", "c", "f", "length_unparsed", "e")
SEVERITY = {"warn": 2, "check": 1, "ok": 0}

UNREADABLE = "原本の該当箇所が判読できません"
UNKNOWN_STANDARD = "同梱の規格表に無い規格のため、寸法およびグレードの妥当性を自動検証していません"
LENGTH_UNPARSED = "長さの表記を換算できません"

_NUMBER = re.compile(r"^\d+(?:\.\d+)?$")


@dataclass(frozen=True)
class Source:
    """引用元 1 つ（T-11 / T-12 の書類・位置・ページ・該当テキスト）。"""

    document_id: str
    file_name: str
    location: str
    page: int | None = None
    text: str = ""


@dataclass
class FieldState:
    value: str | None
    sources: list[Source] = field(default_factory=list)
    unreadable: bool = False
    manually_edited: bool = False
    confirmed: bool = False
    candidates: list[tuple[str, Source]] = field(default_factory=list)  # (d) の候補（T-12）
    judgement: str = "ok"
    rule: str | None = None
    reason: str | None = None


@dataclass
class LineState:
    id: str
    line_no: int
    source_document_id: str | None  # 書類どうしでまとめた行と、手で追加した行は None
    fields: dict[str, FieldState]
    is_manually_added: bool = False
    absorbed_ids: list[str] = field(default_factory=list)  # この行にまとめて消える行


@dataclass(frozen=True)
class StandardsTable:
    """同梱の 4 規格の表（T-05, T-06, T-16）。"""

    codes: frozenset[str]
    dimensions: frozenset[tuple[str, Decimal, Decimal]]
    grades: frozenset[tuple[str, str]]

    def code_of(self, standard: str | None) -> str | None:
        """抽出した規格の表記を、表の規格に突き合わせる。無ければ None。"""
        if standard is None:
            return None
        wanted = _text_key(standard)
        return next((code for code in sorted(self.codes) if _text_key(code) == wanted), None)

    def has_dimension(self, code: str, od: Decimal, wt: Decimal) -> bool:
        return (code, od, wt) in self.dimensions  # Decimal は 168.3 と 168.30 を同じとみなす

    def has_grade(self, code: str, grade: str) -> bool:
        wanted = _text_key(grade)
        return any(c == code and _text_key(g) == wanted for c, g in self.grades)


def candidate_order(candidate: tuple[str, Source]) -> tuple[str, str, str]:
    """(d) の候補の並び（ファイル名・位置・値の順）。

    T-12 は並びを持たないので、読むたびにこの順にする。
    """
    value, source = candidate
    return source.file_name, source.location, value


def _text_key(value: str) -> str:
    return " ".join(value.split()).casefold()


def _number(value: str | None) -> Decimal | None:
    if value is None or not _NUMBER.match(value.strip()):
        return None
    try:
        return Decimal(value.strip())
    except InvalidOperation:
        return None


def _same_value(name: str, left: str, right: str) -> bool:
    if name in NUMERIC_FIELDS:
        a, b = _number(left), _number(right)
        if a is not None and b is not None:
            return a == b
    return _text_key(left) == _text_key(right)


def _item_key(line: LineState) -> tuple[str, str, Decimal, Decimal] | None:
    """同じ品目の判定に使う 4 つ（規格・グレード・外径・肉厚）。どれかが欠ければ None（R-06-7）。"""
    std, grade = line.fields["std"].value, line.fields["grade"].value
    od, wt = _number(line.fields["od"].value), _number(line.fields["wt"].value)
    if std is None or grade is None or od is None or wt is None:
        return None
    return _text_key(std), _text_key(grade), od, wt


# ---------------------------------------------------------------- まとめ（R-06-7）


def _merge_field(name: str, parts: list[tuple[LineState, FieldState]]) -> FieldState:
    """値の同じ項目は 1 つにして引用元を両方残し、違えば空欄にして候補を残す（R-06-6）。"""
    present = [(f.value, f) for _, f in parts if f.value is not None]
    if not present:
        return FieldState(
            value=None,
            sources=[s for _, f in parts for s in f.sources],
            unreadable=any(f.unreadable for _, f in parts),
        )
    sources = [s for _, f in present for s in f.sources]
    first = present[0][0]
    if all(_same_value(name, first, value) for value, _ in present):
        return FieldState(value=first, sources=sources)
    candidates = sorted(
        ((value, f.sources[0]) for value, f in present if f.sources), key=candidate_order
    )
    return FieldState(value=None, sources=sources, candidates=candidates)


def _merge(lines: list[LineState]) -> list[LineState]:
    groups: dict[tuple[str, str, Decimal, Decimal], list[LineState]] = defaultdict(list)
    for line in lines:
        key = _item_key(line)
        if key is not None and line.source_document_id is not None:
            groups[key].append(line)
    absorbed: set[str] = set()
    for group in groups.values():
        documents = [line.source_document_id for line in group]
        if len(group) < 2 or len(set(documents)) != len(documents):
            continue  # 別の書類どうしの 1 行ずつだけをまとめる。同じ書類の 2 行は重複（e）
        keep, rest = group[0], group[1:]
        keep.fields = {
            name: _merge_field(name, [(line, line.fields[name]) for line in group])
            for name in FIELDS
        }
        keep.source_document_id = None
        keep.absorbed_ids = keep.absorbed_ids + [line.id for line in rest]
        absorbed.update(line.id for line in rest)
    kept = [line for line in lines if line.id not in absorbed]
    for number, line in enumerate(kept, start=1):
        line.line_no = number
    return kept


# ---------------------------------------------------------------- 判定（R-06-1）


def _findings(line: LineState, table: StandardsTable) -> dict[str, list[tuple[str, str, str]]]:
    """項目 → [(判定, 規則, 理由)]。"""
    found: dict[str, list[tuple[str, str, str]]] = defaultdict(list)
    fields = line.fields
    for name, item in fields.items():
        if item.value is None and item.candidates:
            files = " / ".join(f"{source.file_name}: {value}" for value, source in item.candidates)
            found[name].append(
                (
                    "warn",
                    "d",
                    f"書類どうしで値が食い違います（{files}）。"
                    "値は入れていません。候補から選ぶか、正しい値を入力してください",
                )
            )
        elif item.value is None and item.unreadable:
            found[name].append(("warn" if name in REQUIRED else "check", "unreadable", UNREADABLE))
        elif item.value is None and name in REQUIRED:
            label = LABELS[name]
            if line.is_manually_added or item.manually_edited:
                reason = f"必須項目「{label}」が空欄です"
            else:
                reason = f"必須項目「{label}」が原本にありません。値は補っていません"
            found[name].append(("warn", "a", reason))

    standard = fields["std"].value
    code = table.code_of(standard)
    if standard is not None and code is None:  # (f) 未知の規格には (b)(c) をかけない（R-06-3）
        found["std"].append(("check", "f", UNKNOWN_STANDARD))
        found["grade"].append(("check", "f", UNKNOWN_STANDARD))
    elif code is not None:
        od, wt = _number(fields["od"].value), _number(fields["wt"].value)
        if od is not None and wt is not None and not table.has_dimension(code, od, wt):
            reason = (
                f"外径 {fields['od'].value} mm と肉厚 {fields['wt'].value} mm の組み合わせは "
                f"{code} の寸法表にありません（外径と肉厚の取り違えの可能性）"
            )
            found["od"].append(("warn", "b", reason))
            found["wt"].append(("warn", "b", reason))
        grade = fields["grade"].value
        if grade is not None and not table.has_grade(code, grade):
            found["grade"].append(("warn", "c", f"グレード {grade} は {code} にありません"))

    length = fields["len"].value
    if (
        length is not None
        and length.strip().upper() not in LENGTH_SYMBOLS
        and _number(length) is None
    ):
        found["len"].append(("check", "length_unparsed", LENGTH_UNPARSED))
    return found


def _mark_duplicates(lines: list[LineState], found: dict[str, dict[str, list[Any]]]) -> None:
    """(e) 4 つが同じ行が 2 つ以上あれば、それぞれの外径・肉厚に要確認。

    要確認を付ける項目はモック #S-04 の 9 行目に合わせた。
    """
    groups: dict[tuple[str, str, Decimal, Decimal], list[LineState]] = defaultdict(list)
    for line in lines:
        key = _item_key(line)
        if key is not None:
            groups[key].append(line)
    for group in groups.values():
        if len(group) < 2:
            continue
        for line in group:
            other = min(o.line_no for o in group if o is not line)
            reason = f"{other} 行目と同じ内容の行です（重複の可能性）"
            for name in ("od", "wt"):
                found[line.id][name].append(("check", "e", reason))


def _pick(findings: list[tuple[str, str, str]]) -> tuple[str, str, str]:
    return min(findings, key=lambda f: (-SEVERITY[f[0]], RULE_ORDER.index(f[1])))


def _judge(lines: list[LineState], table: StandardsTable) -> list[LineState]:
    found = {line.id: _findings(line, table) for line in lines}
    _mark_duplicates(lines, found)
    for line in lines:
        for name, item in line.fields.items():
            hits = found[line.id].get(name)
            if hits:
                item.judgement, item.rule, item.reason = _pick(hits)
            else:
                item.judgement, item.rule, item.reason = "ok", None, None
    return lines


def validate(lines: list[LineState], table: StandardsTable) -> list[LineState]:
    """まとめてから、すべての品目行のすべての項目に判定を付けた新しい行を返す（入力は変えない）。"""
    return _judge(_merge(copy.deepcopy(lines)), table)


def rejudge(lines: list[LineState], table: StandardsTable) -> list[LineState]:
    """手修正のあとのかけ直し（R-10-1、API-17）。入力は変えない。

    行はまとめない。(d) はかけ直さない: 手修正した項目は候補を見ずに判定し、
    手を付けていない食い違いの項目は、値が空欄で候補があるので (d) のまま残る。
    """
    # 書き換えるのは各項目の判定と候補（付け替えるだけ）なので、項目を浅く写せば入力は変わらない。
    # 200 行を deepcopy すると API-17 が 1 秒（N-02）に収まらないため
    result = []
    for line in lines:
        fields = {name: replace(item) for name, item in line.fields.items()}
        for item in fields.values():
            if item.manually_edited:
                item.candidates = []
        result.append(replace(line, fields=fields))
    return _judge(result, table)


def is_open_field(item: FieldState) -> bool:
    """未解消の項目: 要確認・警告で、確認済みでないもの（R-06-4）。"""
    return item.judgement in {"check", "warn"} and not item.confirmed


def is_open_line(line: LineState) -> bool:
    return any(is_open_field(item) for item in line.fields.values())


def open_count(lines: list[LineState]) -> int:
    """未解消の項目の件数（TOOL-09 の open_count）。"""
    return sum(is_open_field(item) for line in lines for item in line.fields.values())


# ---------------------------------------------------------------- TOOL-06


def lookup_standard(
    table: StandardsTable,
    standard: str,
    od_mm: str | None,
    wt_mm: str | None,
    grade: str | None,
) -> dict[str, bool | None]:
    code = table.code_of(standard)
    if code is None:
        return {"known_standard": False, "dimension_exists": None, "grade_exists": None}
    od, wt = _number(od_mm), _number(wt_mm)
    return {
        "known_standard": True,
        "dimension_exists": None if od is None or wt is None else table.has_dimension(code, od, wt),
        "grade_exists": None if grade is None else table.has_grade(code, grade),
    }

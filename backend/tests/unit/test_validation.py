"""仕様の検証（R-06-1〜R-06-7、TOOL-09 の判定とまとめ、TOOL-06 の規格表）。

TC-031〜TC-038, TC-085, TC-127〜TC-129、TC-024 の TOOL-09 の部分。
文言は 04-screens.md S-04 の判定の理由の表。
"""

from decimal import Decimal

from app.domain.validation import (
    FieldState,
    LineState,
    Source,
    StandardsTable,
    is_open_line,
    lookup_standard,
    open_count,
    rejudge,
    validate,
)

TABLE = StandardsTable(
    codes=frozenset({"API 5L", "ASTM A106", "ASTM A53", "JIS G3454"}),
    dimensions=frozenset(
        {
            ("API 5L", Decimal("168.3"), Decimal("7.11")),
            ("ASTM A106", Decimal("168.3"), Decimal("7.11")),
            ("ASTM A106", Decimal("114.3"), Decimal("6.02")),
        }
    ),
    grades=frozenset({("API 5L", "X52"), ("ASTM A106", "B")}),
)

BASE = {
    "desc": "Seamless Pipe",
    "std": "ASTM A106",
    "grade": "B",
    "od": "168.3",
    "wt": "7.11",
    "len": "12000",
    "end": "BE",
    "qty": "40",
    "unit": "本",
    "deliv": "2027-04-10",
    "rem": None,
}


def line(
    line_no: int,
    document: str = "doc-x",
    file_name: str = "Item.xlsx",
    manual: bool = False,
    **overrides: str | None,
) -> LineState:
    fields = {}
    for name, value in {**BASE, **overrides}.items():
        fields[name] = FieldState(
            value=value,
            sources=[Source(document, file_name, f"Sheet1!{name}{line_no}", None, value or "")],
        )
    return LineState(
        id=f"row-{line_no}",
        line_no=line_no,
        source_document_id=None if manual else document,
        is_manually_added=manual,
        fields=fields,
    )


def judged(lines: list[LineState]) -> dict[tuple[int, str], tuple[str, str | None, str | None]]:
    """(No, 項目) → (判定, 規則, 理由)。ok 以外だけ。"""
    return {
        (ln.line_no, name): (f.judgement, f.rule, f.reason)
        for ln in lines
        for name, f in ln.fields.items()
        if f.judgement != "ok"
    }


def test_tc127_a_line_without_problems_is_ok_everywhere() -> None:
    lines = validate([line(1)], TABLE)
    assert judged(lines) == {}
    assert open_count(lines) == 0


def test_tc031_swapped_outer_diameter_and_wall_thickness_is_a_warning() -> None:
    lines = validate([line(1, od="7.11", wt="168.3")], TABLE)

    reason = (
        "外径 7.11 mm と肉厚 168.3 mm の組み合わせは ASTM A106 の寸法表にありません"
        "（外径と肉厚の取り違えの可能性）"
    )
    assert judged(lines) == {(1, "od"): ("warn", "b", reason), (1, "wt"): ("warn", "b", reason)}


def test_tc031_dimensions_are_compared_as_numbers() -> None:
    assert judged(validate([line(1, od="168.30", wt="7.110")], TABLE)) == {}


def test_tc032_grade_that_the_standard_does_not_have_is_a_warning() -> None:
    lines = validate([line(1, grade="X52")], TABLE)
    assert judged(lines) == {(1, "grade"): ("warn", "c", "グレード X52 は ASTM A106 にありません")}


def test_tc032_grade_is_compared_without_case_and_extra_spaces() -> None:
    assert judged(validate([line(1, grade=" b ")], TABLE)) == {}


def test_tc033_missing_required_items_are_warnings() -> None:
    lines = validate([line(1, deliv=None, qty=None)], TABLE)
    assert judged(lines) == {
        (1, "qty"): ("warn", "a", "必須項目「数量」が原本にありません。値は補っていません"),
        (1, "deliv"): ("warn", "a", "必須項目「納期」が原本にありません。値は補っていません"),
    }


def test_tc033_missing_required_item_on_a_manual_line_says_blank() -> None:
    lines = validate([line(1, manual=True, od=None)], TABLE)
    assert judged(lines)[(1, "od")] == ("warn", "a", "必須項目「外径 (mm)」が空欄です")


def test_tc033_missing_optional_item_is_ok() -> None:
    assert judged(validate([line(1, rem=None, end=None)], TABLE)) == {}


def test_tc034_tc038_tc128_same_item_from_two_documents_is_merged_with_a_quantity_conflict() -> (
    None
):
    excel = line(3, document="doc-x", file_name="Item.xlsx", qty="40")
    pdf = line(7, document="doc-p", file_name="Spec.pdf", qty="42")

    lines = validate([line(1, std="API 5L", grade="X52"), excel, pdf], TABLE)

    assert [ln.line_no for ln in lines] == [1, 2]
    merged = lines[1]
    assert merged.id == "row-3"  # 先の行に、後の行をまとめる
    assert merged.absorbed_ids == ["row-7"]
    assert merged.source_document_id is None
    qty = merged.fields["qty"]
    assert qty.value is None
    assert (qty.judgement, qty.rule) == ("warn", "d")
    assert qty.reason == (
        "書類どうしで値が食い違います（Item.xlsx: 40 / Spec.pdf: 42）。"
        "値は入れていません。候補から選ぶか、正しい値を入力してください"
    )
    assert [(value, source.file_name) for value, source in qty.candidates] == [
        ("40", "Item.xlsx"),
        ("42", "Spec.pdf"),
    ]
    od = merged.fields["od"]  # 値が同じ項目は、両方の引用元を残す
    assert od.value == "168.3" and od.judgement == "ok"
    assert [s.file_name for s in od.sources] == ["Item.xlsx", "Spec.pdf"]


def test_tc128_a_value_missing_in_one_document_is_taken_from_the_other() -> None:
    excel = line(1, document="doc-x", file_name="Item.xlsx")
    pdf = line(2, document="doc-p", file_name="Spec.pdf", deliv=None)

    lines = validate([excel, pdf], TABLE)

    assert len(lines) == 1
    assert lines[0].fields["deliv"].value == "2027-04-10"
    assert [s.file_name for s in lines[0].fields["deliv"].sources] == ["Item.xlsx"]
    assert judged(lines) == {}


def test_tc035_tc038_tc128_same_lines_in_one_document_stay_and_are_checked_as_duplicates() -> None:
    lines = validate([line(1), line(2, qty="99")], TABLE)

    assert [ln.line_no for ln in lines] == [1, 2]
    assert judged(lines) == {
        (1, "od"): ("check", "e", "2 行目と同じ内容の行です（重複の可能性）"),
        (1, "wt"): ("check", "e", "2 行目と同じ内容の行です（重複の可能性）"),
        (2, "od"): ("check", "e", "1 行目と同じ内容の行です（重複の可能性）"),
        (2, "wt"): ("check", "e", "1 行目と同じ内容の行です（重複の可能性）"),
    }


def test_lines_with_a_missing_key_item_are_not_merged() -> None:
    lines = validate(
        [line(1, document="doc-x", grade=None), line(2, document="doc-p", grade=None)], TABLE
    )
    assert len(lines) == 2


def test_merging_is_not_done_when_a_document_has_the_same_item_twice() -> None:
    lines = validate(
        [line(1, document="doc-x"), line(2, document="doc-x"), line(3, document="doc-p")], TABLE
    )
    assert len(lines) == 3
    assert {(n, f) for (n, f), (_, rule, _) in judged(lines).items() if rule == "e"} == {
        (n, f) for n in (1, 2, 3) for f in ("od", "wt")
    }


def test_tc036_unknown_standard_is_checked_on_standard_and_grade() -> None:
    reason = "同梱の規格表に無い規格のため、寸法およびグレードの妥当性を自動検証していません"
    lines = validate([line(1, std="EN 10216-2", grade="P265GH")], TABLE)
    assert judged(lines) == {
        (1, "std"): ("check", "f", reason),
        (1, "grade"): ("check", "f", reason),
    }


def test_tc085_unknown_standard_skips_dimension_and_grade_rules() -> None:
    lines = validate([line(1, std="EN 10216-2", grade="X52", od="7.11", wt="168.3")], TABLE)
    result = judged(lines)
    assert result[(1, "std")][1] == "f" and result[(1, "grade")][1] == "f"
    assert (1, "od") not in result and (1, "wt") not in result


def test_tc127_unreadable_required_item_is_a_warning_and_optional_is_checked() -> None:
    source = line(1, od=None, end=None)
    source.fields["od"].unreadable = True
    source.fields["end"].unreadable = True

    result = judged(validate([source], TABLE))

    assert result[(1, "od")] == ("warn", "unreadable", "原本の該当箇所が判読できません")
    assert result[(1, "end")] == ("check", "unreadable", "原本の該当箇所が判読できません")


def test_tc024_tc127_length_that_cannot_be_converted_is_checked() -> None:
    result = judged(validate([line(1, len="5-7m")], TABLE))
    assert result == {(1, "len"): ("check", "length_unparsed", "長さの表記を換算できません")}
    for value in ("SRL", "DRL", "12000.00", "6000"):
        assert judged(validate([line(1, len=value)], TABLE)) == {}


def test_tc037_tc127_validating_twice_gives_the_same_result() -> None:
    sources = [
        line(1, document="doc-x", file_name="Item.xlsx", qty="40"),
        line(2, document="doc-p", file_name="Spec.pdf", qty="42"),
        line(3, grade="X52", deliv=None),
        line(4, std="EN 10216-2"),
    ]
    first = validate(sources, TABLE)
    snapshot = judged(first)

    second = validate(first, TABLE)

    assert judged(second) == snapshot
    assert [ln.id for ln in second] == [ln.id for ln in first]
    assert second[0].fields["qty"].candidates == first[0].fields["qty"].candidates


def test_choosing_a_candidate_clears_the_conflict() -> None:
    merged = validate(
        [line(1, document="doc-x", qty="40"), line(2, document="doc-p", qty="42")], TABLE
    )
    merged[0].fields["qty"].value = "42"

    again = validate(merged, TABLE)

    assert judged(again) == {}


# ---------------------------------------------------------------- 手修正のあとのかけ直し（R-10-1）


def test_tc053_rejudging_after_fixing_the_wall_thickness_turns_the_warning_ok() -> None:
    lines = validate([line(1, wt="5.54")], TABLE)
    assert judged(lines)[(1, "wt")][1] == "b"
    lines[0].fields["wt"].value = "7.11"
    lines[0].fields["wt"].manually_edited = True

    again = rejudge(lines, TABLE)

    assert judged(again) == {}


def test_rejudging_does_not_merge_lines_from_different_documents() -> None:
    excel = line(1, document="doc-x", file_name="Item.xlsx")
    pdf = line(2, document="doc-p", file_name="Spec.pdf")

    again = rejudge([excel, pdf], TABLE)

    assert [ln.line_no for ln in again] == [1, 2]
    assert (again[0].fields["od"].rule, again[1].fields["od"].rule) == ("e", "e")  # 重複は見る


def test_rejudging_keeps_an_untouched_conflict_and_drops_it_once_edited() -> None:
    merged = validate(
        [line(1, document="doc-x", qty="40"), line(2, document="doc-p", qty="42")], TABLE
    )

    kept = rejudge(merged, TABLE)
    merged[0].fields["qty"].manually_edited = True  # 空欄のまま手修正した
    edited = rejudge(merged, TABLE)

    assert kept[0].fields["qty"].rule == "d"
    assert (edited[0].fields["qty"].rule, edited[0].fields["qty"].reason) == (
        "a",
        "必須項目「数量」が空欄です",
    )


def test_tc129_open_lines_and_open_count() -> None:
    lines = validate([line(1, grade="X52"), line(2, std="API 5L", grade="X52")], TABLE)
    warned = lines[0]
    assert is_open_line(warned) and open_count(lines) == 1

    warned.fields["grade"].confirmed = True

    assert not is_open_line(warned)
    assert open_count(lines) == 0
    assert warned.fields["grade"].judgement == "warn"  # 確認済みでも判定は残る


def test_tool06_lookup_standard() -> None:
    assert lookup_standard(TABLE, "ASTM A106", "114.3", "6.02", "b") == {
        "known_standard": True,
        "dimension_exists": True,
        "grade_exists": True,
    }
    assert lookup_standard(TABLE, "ASTM A106", "8.18", "219.1", "X52") == {
        "known_standard": True,
        "dimension_exists": False,
        "grade_exists": False,
    }
    assert lookup_standard(TABLE, "ASTM A106", None, "6.02", None) == {
        "known_standard": True,
        "dimension_exists": None,
        "grade_exists": None,
    }
    assert lookup_standard(TABLE, "EN 10216-2", "114.3", "6.02", "P265GH") == {
        "known_standard": False,
        "dimension_exists": None,
        "grade_exists": None,
    }

"""一致率・引用元の付与率・外への送り先の数え方。

09-verification.md 冒頭、AC-05-1, AC-05-2, AC-05-8。

評価・実API（tests/eval/test_eval_real_api.py）が使う数え方を、手で作った出力で確かめる。
"""

from typing import Any

from tests.eval.metrics import citation_rate, external_calls, match_rate, refine_rounds_called

EXPECTED = [
    {
        "no": 1,
        "od": "168.3",
        "wt": "7.11",
        "grade": "X52",
        "qty": "120",
        "unit": "本",
        "deliv": "2027-02-15",
    },
    {"no": 2, "od": "219.1", "wt": "8.18", "grade": "B", "qty": "1.5", "unit": "t", "deliv": None},
]


def actual(**over: Any) -> dict[str, Any]:
    row = {
        "od": "168.30",
        "wt": "7.110",
        "grade": " x52 ",
        "qty": "120.0",
        "unit": "本",
        "deliv": "2027-02-15",
    }
    return {**row, **over}


def test_match_rate_compares_the_five_required_items_with_the_09_rules() -> None:
    second = {"od": "219.10", "wt": "8.18", "grade": "B", "qty": "1.5", "unit": "t", "deliv": None}

    assert match_rate(EXPECTED, [actual(), second]) == 1.0  # 数値・大文字小文字と空白・空欄どうし


def test_match_rate_counts_mismatches_per_item() -> None:
    second = {
        "od": "219.10",
        "wt": "8.18",
        "grade": "B",
        "qty": "15",
        "unit": "t",
        "deliv": "2027-01-01",
    }

    assert match_rate(EXPECTED, [actual(), second]) == 8 / 10  # 数量と納期（空欄の正解に値）


def test_match_rate_needs_the_same_unit_for_quantity() -> None:
    assert match_rate(EXPECTED[:1], [actual(unit="m")]) == 4 / 5


def test_missing_agent_lines_are_all_mismatches() -> None:
    assert match_rate(EXPECTED, [actual()]) == 5 / 10


def test_citation_rate_counts_lines_with_at_least_one_citation() -> None:
    lines = [{"citations": 3}, {"citations": 1}, {"citations": 0}, {"citations": 2}]
    assert citation_rate(lines) == 3 / 4
    assert citation_rate([]) == 1.0


def test_external_calls_are_tools_outside_the_product() -> None:
    trace = [
        {"kind": "tool_call", "tool": "mcp__salt__read_xlsx"},
        {"kind": "tool_call", "tool": "WebSearch"},
        {"kind": "tool_call", "tool": "mcp__other__fetch"},
        {"kind": "text", "text": "WebSearch"},
    ]
    assert external_calls(trace) == ["WebSearch", "mcp__other__fetch"]


def test_refine_rounds_are_the_calls_to_refine_once() -> None:
    trace = [
        {"kind": "tool_call", "tool": "mcp__salt__refine_once"},
        {"kind": "subagent_started", "role": "rereader"},
        {"kind": "subagent_started", "role": "rereader"},
        {"kind": "tool_call", "tool": "mcp__salt__refine_once"},
    ]
    assert refine_rounds_called(trace) == 2

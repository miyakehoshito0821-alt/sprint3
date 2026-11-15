"""TOOL-06 規格表を引く（T-05・T-06・T-16）と、サンプルの正解に TOOL-09 の判定をかけた結果。

サンプル 1〜5 の正解の行（すでにまとめた形）に検証をかけると、
正解 JSON の expect に書いた判定が出る。
"""

import json
from typing import Any

import pytest
from sqlalchemy import Engine

from app.agent.tools.standards import load_standards, look_up_standard
from app.domain.validation import FIELDS, FieldState, LineState, Source, validate
from tests.fixtures.generate import FIXTURES_DIR


def test_tool06_looks_up_the_bundled_standards(engine: Engine) -> None:
    assert look_up_standard(engine, "API 5L", "168.3", "7.11", "X52") == {
        "known_standard": True,
        "dimension_exists": True,
        "grade_exists": True,
    }
    assert look_up_standard(engine, "astm a106", "8.18", "219.1", "X52") == {
        "known_standard": True,
        "dimension_exists": False,
        "grade_exists": False,
    }
    assert look_up_standard(engine, "EN 10216-2", None, None, None)["known_standard"] is False


def test_tool06_loads_four_standards(engine: Engine) -> None:
    table = load_standards(engine)
    assert table.codes == {"API 5L", "ASTM A106", "ASTM A53", "JIS G3454"}


def sample_lines(sample: str) -> tuple[list[LineState], list[dict[str, Any]]]:
    data = json.loads((FIXTURES_DIR / "samples" / sample / "expected.json").read_text("utf-8"))
    lines = []
    for row in data["lines"]:
        expect = row.get("expect", {})
        fields = {}
        for name in FIELDS:
            item = expect.get(name, {})
            fields[name] = FieldState(
                value=row[name],
                sources=[Source("doc", row["source"][0], "loc")],
                unreadable=item.get("rule") == "unreadable",
                candidates=[
                    (c["value"], Source("doc", c["source"], "loc"))
                    for c in item.get("candidates", [])
                ],
            )
        lines.append(LineState(f"row-{row['no']}", row["no"], None, fields))
    return lines, data["lines"]


@pytest.mark.parametrize("sample", ["01", "02", "03", "04", "05"])
def test_tool09_sample_answers_get_the_expected_judgements(engine: Engine, sample: str) -> None:
    lines, rows = sample_lines(sample)

    judged = validate(lines, load_standards(engine))

    actual = {
        (line.line_no, name): field.rule
        for line in judged
        for name, field in line.fields.items()
        if field.judgement != "ok"
    }
    expected = {
        (row["no"], name): item["rule"]
        for row in rows
        for name, item in row.get("expect", {}).items()
        if "rule" in item
    }
    assert actual == expected

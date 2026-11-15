"""結果の保存・検証・進捗・完了の判定。

TOOL-09〜TOOL-12（03-agent.md）、GR-03, GR-05、R-05-9, R-07-5。

TC-084, TC-130 の 1 行目, TC-131。作業領域は run_id に属する T-09〜T-12。
"""

from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, text

from app.agent.tools.context import RunContext, ToolError
from app.agent.tools.documents import list_documents
from app.agent.tools.finish import finish_run
from app.agent.tools.progress import report_progress
from app.agent.tools.save import correct_item, extract_rows, mark_document
from app.agent.tools.validate import validate_workspace
from tests.fixtures.generate import FIXTURES_DIR
from tests.helpers.runs import new_case, start_reading, start_run
from tests.integration.conftest import login

BOOK = FIXTURES_DIR / "samples" / "01" / "ItemList_K-Plant_Piping.xlsx"
SPEC = FIXTURES_DIR / "samples" / "02" / "RFQ_L-Pipeline_Spec.pdf"
CLEAN = {
    "desc": "Line Pipe",
    "std": "API 5L",
    "grade": "X52",
    "od": "168.30",
    "wt": "7.11",
    "len": "12000.00",
    "end": "BE",
    "qty": "120",
    "unit": "本",
    "deliv": "2027-02-15",
    "rem": None,
}


def row(doc_id: str, n: int, **overrides: str | None) -> dict[str, Any]:
    items = {}
    for name, value in {**CLEAN, **overrides}.items():
        items[name] = {
            "value": value,
            "sources": [
                {
                    "doc_id": doc_id,
                    "location": f"Item List!{name}{n}",
                    "text": value or "",
                    "page": None,
                }
            ],
            "unreadable": False,
            "inch_original": None,
        }
    return {"row_key": f"r{n}", "items": items}


def docs(ctx: RunContext) -> dict[str, str]:
    return {d["file_name"]: d["doc_id"] for d in list_documents(ctx)}


@pytest.fixture
def ctx(client: TestClient, engine: Engine, tmp_path: Path) -> RunContext:
    login(client)
    case_id = new_case(client, "保存の案件", [BOOK, SPEC])
    with engine.begin() as connection:
        connection.execute(text("UPDATE cases SET status = '実行中' WHERE id = :c"), {"c": case_id})
    return start_run(engine, case_id, tmp_path)


def value_of(engine: Engine, row_id: str, item: str) -> str | None:
    with engine.connect() as connection:
        value: str | None = connection.execute(
            text("SELECT value FROM line_fields WHERE item_line_id = :r AND field_name = :f"),
            {"r": row_id, "f": item},
        ).scalar_one()
    return value


def mark_all_read(ctx: RunContext) -> None:
    for doc_id in docs(ctx).values():
        start_reading(ctx, doc_id)
        mark_document(ctx, doc_id, "読込済")


# ---------------------------------------------------------------- TOOL-10 extract


def test_tool10_extract_writes_lines_items_and_citations(ctx: RunContext, engine: Engine) -> None:
    book = docs(ctx)[BOOK.name]

    result = extract_rows(ctx, book, [row(book, 1), row(book, 2, od="219.10", wt="8.18")])

    assert result["saved"] == 2 and result["total_rows"] == 2 and len(result["row_ids"]) == 2
    with engine.connect() as connection:
        lines = connection.execute(
            text(
                "SELECT id, line_no, source_document_id FROM item_lines"
                " WHERE run_id = :r ORDER BY line_no"
            ),
            {"r": ctx.run_id},
        ).all()
        fields = connection.execute(
            text(
                "SELECT count(*) FROM line_fields f JOIN item_lines l ON l.id = f.item_line_id"
                " WHERE l.run_id = :r"
            ),
            {"r": ctx.run_id},
        ).scalar_one()
        citation = connection.execute(
            text(
                "SELECT c.location, c.text_snippet FROM field_citations c"
                " JOIN line_fields f ON f.id = c.line_field_id"
                " WHERE f.item_line_id = :l AND f.field_name = 'od'"
            ),
            {"l": result["row_ids"][1]},
        ).one()
    assert [(str(i), n) for i, n, _ in lines] == [
        (r, n) for n, r in enumerate(result["row_ids"], 1)
    ]
    assert all(str(d) == book for _, _, d in lines)
    assert fields == 22  # 1 行に 11 項目
    assert tuple(citation) == ("Item List!od2", "219.10")
    assert value_of(engine, result["row_ids"][0], "rem") is None


def test_tool10_extract_adds_after_existing_lines(ctx: RunContext) -> None:
    book, spec = docs(ctx)[BOOK.name], docs(ctx)[SPEC.name]
    extract_rows(ctx, book, [row(book, 1)])

    result = extract_rows(ctx, spec, [row(spec, 1, std="ASTM A106", grade="B")])

    assert result == {"saved": 1, "row_ids": result["row_ids"], "total_rows": 2}


def test_tool10_extract_rejects_sources_outside_the_run_and_unknown_items(ctx: RunContext) -> None:
    book = docs(ctx)[BOOK.name]
    stranger = row(book, 1)
    stranger["items"]["od"]["sources"][0]["doc_id"] = "00000000-0000-0000-0000-000000000000"
    unknown = row(book, 2)
    unknown["items"]["price"] = unknown["items"]["rem"]

    with pytest.raises(ToolError) as outside:
        extract_rows(ctx, book, [stranger])
    with pytest.raises(ToolError) as item:
        extract_rows(ctx, book, [unknown])

    assert outside.value.code == "DOC_NOT_IN_RUN"
    assert item.value.code == "INVALID_ARGUMENT"


def test_tc130_the_201st_line_is_rejected_and_nothing_is_saved(ctx: RunContext) -> None:
    book = docs(ctx)[BOOK.name]
    extract_rows(ctx, book, [row(book, n, qty=str(n)) for n in range(1, 201)])

    with pytest.raises(ToolError) as error:
        extract_rows(ctx, book, [row(book, 201), row(book, 202)])

    assert error.value.code == "ROW_LIMIT"
    assert validate_workspace(ctx)["results"][-1]["row_id"]  # 200 行は残っている
    assert len({r["row_id"] for r in validate_workspace(ctx)["results"]}) == 200


# ---------------------------------------------------------------- TOOL-10 correct（自己修正）


def test_tool10_correct_changes_the_value_and_keeps_the_record(
    ctx: RunContext, engine: Engine
) -> None:
    book = docs(ctx)[BOOK.name]
    row_id = extract_rows(ctx, book, [row(book, 1, deliv=None)])["row_ids"][0]
    source = {"doc_id": book, "location": "Item List!K5", "text": "2027/02/15", "page": None}

    result = correct_item(ctx, row_id, "deliv", "2027-02-15", source, "セル K5 に納期があった")

    assert result["saved"] == 1
    with engine.connect() as connection:
        field = connection.execute(
            text(
                "SELECT value, auto_fixed_from, auto_fix_reason FROM line_fields"
                " WHERE item_line_id = :r AND field_name = 'deliv'"
            ),
            {"r": row_id},
        ).one()
        locations = (
            connection.execute(
                text(
                    "SELECT c.location FROM field_citations c"
                    " JOIN line_fields f ON f.id = c.line_field_id"
                    " WHERE f.item_line_id = :r AND f.field_name = 'deliv' ORDER BY c.sort_order"
                ),
                {"r": row_id},
            )
            .scalars()
            .all()
        )
    assert tuple(field) == ("2027-02-15", "", "セル K5 に納期があった")  # 空欄からの修正は空文字
    assert locations[0] == "Item List!K5"


def test_tc084_correct_without_a_source_is_rejected(ctx: RunContext, engine: Engine) -> None:
    book = docs(ctx)[BOOK.name]
    row_id = extract_rows(ctx, book, [row(book, 1, grade="X99")])["row_ids"][0]

    with pytest.raises(ToolError) as error:
        correct_item(ctx, row_id, "grade", "X52", None, "推測")

    assert error.value.code == "SOURCE_REQUIRED"
    assert value_of(engine, row_id, "grade") == "X99"


def test_tc084_correct_on_a_conflicting_item_is_rejected(ctx: RunContext, engine: Engine) -> None:
    book, spec = docs(ctx)[BOOK.name], docs(ctx)[SPEC.name]
    extract_rows(ctx, book, [row(book, 1, qty="40")])
    extract_rows(ctx, spec, [row(spec, 1, qty="42")])
    validate_workspace(ctx)  # 2 行が 1 行にまとまり、数量が食い違いになる
    merged = validate_workspace(ctx)["results"][0]["row_id"]
    source = {"doc_id": spec, "location": "p.1", "text": "42", "page": 1}

    with pytest.raises(ToolError) as error:
        correct_item(ctx, merged, "qty", "42", source, "PDF を採用")

    assert error.value.code == "CONFLICT_ITEM"
    assert value_of(engine, merged, "qty") is None


# ---------------------------------------------------------------- TOOL-09 を作業領域に


def test_tool09_writes_judgements_merges_and_candidates(ctx: RunContext, engine: Engine) -> None:
    book, spec = docs(ctx)[BOOK.name], docs(ctx)[SPEC.name]
    extract_rows(
        ctx, book, [row(book, 1, qty="40"), row(book, 2, grade="X99", od="219.10", wt="8.18")]
    )
    extract_rows(ctx, spec, [row(spec, 1, qty="42")])

    result = validate_workspace(ctx)

    judged = {(r["row_id"], r["item"]): (r["judge"], r["rule"]) for r in result["results"]}
    assert len(judged) == 22  # まとめて 2 行 × 11 項目
    assert result["open_count"] == 2  # 数量の食い違い（d）とグレード（c）
    with engine.connect() as connection:
        lines = connection.execute(
            text(
                "SELECT id, line_no, source_document_id FROM item_lines"
                " WHERE run_id = :r ORDER BY line_no"
            ),
            {"r": ctx.run_id},
        ).all()
        candidates = (
            connection.execute(
                text(
                    "SELECT k.candidate_value FROM field_conflicts k"
                    " JOIN line_fields f ON f.id = k.line_field_id"
                    " WHERE f.item_line_id = :l ORDER BY k.candidate_value"
                ),
                {"l": lines[0].id},
            )
            .scalars()
            .all()
        )
        qty_sources = connection.execute(
            text(
                "SELECT count(*) FROM field_citations c"
                " JOIN line_fields f ON f.id = c.line_field_id"
                " WHERE f.item_line_id = :l AND f.field_name = 'od'"
            ),
            {"l": lines[0].id},
        ).scalar_one()
    assert [n for _, n, _ in lines] == [1, 2]
    assert lines[0].source_document_id is None  # まとめた行
    assert judged[(str(lines[0].id), "qty")] == ("warn", "d")
    assert judged[(str(lines[1].id), "grade")] == ("warn", "c")
    assert candidates == ["40", "42"]
    assert qty_sources == 2  # 値が同じ項目は両方の引用元を残す


def test_tc037_tool09_twice_gives_the_same_result(ctx: RunContext) -> None:
    book, spec = docs(ctx)[BOOK.name], docs(ctx)[SPEC.name]
    extract_rows(ctx, book, [row(book, 1, qty="40"), row(book, 2, deliv=None)])
    extract_rows(ctx, spec, [row(spec, 1, qty="42")])

    first = validate_workspace(ctx)
    second = validate_workspace(ctx)

    assert first == second


# ---------------------------------------------------------------- TOOL-11, mark_document


def test_tool11_reports_progress_to_the_run(ctx: RunContext, engine: Engine) -> None:
    assert report_progress(ctx, "抽出", 1, 2, 12, 3, 1, 0) == {"ok": True}

    with engine.connect() as connection:
        run = connection.execute(
            text(
                "SELECT phase, docs_done, docs_total, line_count, warn_count, check_count"
                " FROM runs WHERE id = :r"
            ),
            {"r": ctx.run_id},
        ).one()
    assert tuple(run) == ("抽出", 1, 2, 12, 3, 1)


def test_tool11_rejects_an_unknown_phase(ctx: RunContext) -> None:
    with pytest.raises(ToolError) as error:
        report_progress(ctx, "完了", 0, 0, 0, 0, 0, 0)
    assert error.value.code == "INVALID_ARGUMENT"


def test_tool10_mark_document_records_the_reading_state(ctx: RunContext) -> None:
    book = docs(ctx)[BOOK.name]
    start_reading(ctx, book)

    mark_document(ctx, book, "読込済")

    assert {d["file_name"]: d["status"] for d in list_documents(ctx)}[BOOK.name] == "読込済"


# ---------------------------------------------------------------- TOOL-12（TC-131）


def case_row(engine: Engine, ctx: RunContext) -> Any:
    with engine.connect() as connection:
        return connection.execute(
            text("SELECT status, current_run_id, needs_rerun FROM cases WHERE id = :c"),
            {"c": ctx.case_id},
        ).one()


def unmet_of(ctx: RunContext) -> list[str]:
    result = finish_run(ctx)
    assert result["ok"] is False
    return [u["condition"] for u in result["unmet"]]


def test_tc131_finishes_with_success_and_adopts_the_workspace(
    ctx: RunContext, engine: Engine
) -> None:
    book = docs(ctx)[BOOK.name]
    with engine.begin() as connection:
        connection.execute(
            text("UPDATE cases SET needs_rerun = true WHERE id = :c"), {"c": ctx.case_id}
        )
    extract_rows(ctx, book, [row(book, 1), row(book, 2, grade="X99", od="219.10", wt="8.18")])
    mark_all_read(ctx)
    validate_workspace(ctx)
    with engine.begin() as connection:
        connection.execute(
            text("UPDATE runs SET refine_rounds = 2 WHERE id = :r"), {"r": ctx.run_id}
        )

    result = finish_run(ctx)

    assert result == {
        "ok": True,
        "outcome": "成功",
        "summary": {
            "rows": 2,
            "warn": 1,
            "check": 0,
            "auto_fixed": 0,
            "refine_rounds": 2,
            "skipped_attachments": [],
        },
    }
    assert tuple(case_row(engine, ctx)) == ("確認中", ctx.run_id, False)
    with engine.connect() as connection:
        run = connection.execute(
            text(
                "SELECT status, phase, line_count, warn_count, check_count, finished_at IS NOT NULL"
                " FROM runs WHERE id = :r"
            ),
            {"r": ctx.run_id},
        ).one()
    assert tuple(run) == ("成功", "完了", 2, 1, 0, True)


def test_tc131_no_items_finishes_as_no_items(ctx: RunContext, engine: Engine) -> None:
    mark_all_read(ctx)

    result = finish_run(ctx)

    assert result["ok"] is True and result["outcome"] == "品目なし"
    assert result["summary"]["rows"] == 0
    assert tuple(case_row(engine, ctx)) == ("確認中", ctx.run_id, False)


def test_tc131_unmet_i_a_document_is_not_read(ctx: RunContext) -> None:
    book = docs(ctx)[BOOK.name]
    extract_rows(ctx, book, [row(book, 1)])
    start_reading(ctx, book)
    mark_document(ctx, book, "読込済")
    validate_workspace(ctx)

    assert unmet_of(ctx) == ["i"]


def test_tc131_unmet_ii_a_line_lacks_an_item(ctx: RunContext, engine: Engine) -> None:
    book = docs(ctx)[BOOK.name]
    row_id = extract_rows(ctx, book, [row(book, 1)])["row_ids"][0]
    mark_all_read(ctx)
    validate_workspace(ctx)
    with engine.begin() as connection:
        connection.execute(
            text("DELETE FROM line_fields WHERE item_line_id = :r AND field_name = 'rem'"),
            {"r": row_id},
        )

    assert unmet_of(ctx) == ["ii"]


def test_tc131_unmet_iii_judgements_are_not_up_to_date(ctx: RunContext) -> None:
    book = docs(ctx)[BOOK.name]
    extract_rows(ctx, book, [row(book, 1, deliv=None)])  # TOOL-09 を呼んでいない
    mark_all_read(ctx)

    assert unmet_of(ctx) == ["iii"]


def test_tc131_unmet_iv_a_line_has_no_citation(ctx: RunContext, engine: Engine) -> None:
    book = docs(ctx)[BOOK.name]
    row_id = extract_rows(ctx, book, [row(book, 1)])["row_ids"][0]
    mark_all_read(ctx)
    validate_workspace(ctx)
    with engine.begin() as connection:
        connection.execute(
            text(
                "DELETE FROM field_citations WHERE line_field_id IN"
                " (SELECT id FROM line_fields WHERE item_line_id = :r)"
            ),
            {"r": row_id},
        )

    assert unmet_of(ctx) == ["iv"]


def test_tc131_unmet_v_open_items_before_two_rounds(ctx: RunContext, engine: Engine) -> None:
    book = docs(ctx)[BOOK.name]
    extract_rows(ctx, book, [row(book, 1, grade="X99")])
    mark_all_read(ctx)
    validate_workspace(ctx)

    assert unmet_of(ctx) == ["v"]
    assert tuple(case_row(engine, ctx))[0] == "実行中"  # ok: false では案件を変えない（GR-03）


def test_tc131_success_replaces_the_previous_result(
    client: TestClient, engine: Engine, ctx: RunContext, tmp_path: Path
) -> None:
    book = docs(ctx)[BOOK.name]
    extract_rows(ctx, book, [row(book, 1)])
    mark_all_read(ctx)
    validate_workspace(ctx)
    assert finish_run(ctx)["ok"] is True
    rerun = start_run(engine, str(ctx.case_id), tmp_path)
    book2 = docs(rerun)[BOOK.name]
    extract_rows(rerun, book2, [row(book2, 1), row(book2, 2, od="219.10", wt="8.18")])
    mark_all_read(rerun)
    validate_workspace(rerun)

    assert finish_run(rerun)["ok"] is True

    with engine.connect() as connection:
        runs = connection.execute(
            text("SELECT run_id, count(*) FROM item_lines WHERE case_id = :c GROUP BY run_id"),
            {"c": ctx.case_id},
        ).all()
    assert [tuple(r) for r in runs] == [(rerun.run_id, 2)]  # 古い実行の行は消える

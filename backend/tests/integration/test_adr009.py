"""ADR-009: .eml の本文の抽出、決まった No、TOOL-03 の切り詰め、エラーの戻り値のトレース。

TC-147, TC-148, TC-149, TC-150。
"""

import asyncio
import json
import threading
from pathlib import Path
from typing import Any

import pytest
from claude_agent_sdk import tool
from fastapi.testclient import TestClient
from sqlalchemy import Engine

from app.agent.client import run_agent
from app.agent.control import RunControl
from app.agent.guardrails import RunLimits
from app.agent.harness import Harness
from app.agent.stub import StubRunner, StubStep
from app.agent.tools.context import RunContext, ToolError
from app.agent.tools.documents import list_documents
from app.agent.tools.eml import expand_eml
from app.agent.tools.readers import read_pdf_text
from app.agent.tools.save import extract_rows, mark_document
from app.agent.tools.validate import validate_workspace
from app.agent.trace import TraceWriter
from tests.fixtures.generate import FIXTURES_DIR
from tests.helpers.runs import new_case, start_reading, start_run
from tests.integration.conftest import login

SAMPLES = FIXTURES_DIR / "samples"
MAIL = SAMPLES / "04" / "RFQ_N-GasPlant.eml"
BOOK = SAMPLES / "01" / "ItemList_K-Plant_Piping.xlsx"
SPEC = SAMPLES / "02" / "RFQ_L-Pipeline_Spec.pdf"


def docs(ctx: RunContext) -> dict[str, dict[str, Any]]:
    return {d["file_name"]: d for d in list_documents(ctx)}


class Recording:
    """抽出サブエージェントの代わり。受け取った依頼を残し、読込済にする。"""

    def __init__(self, ctx: RunContext) -> None:
        self.ctx = ctx
        self.payloads: dict[str, dict[str, Any]] = {}

    async def __call__(self, role: str, payload: dict[str, Any]) -> None:
        self.payloads[payload["file_name"]] = payload
        mark_document(self.ctx, payload["doc_id"], "読込済")


@pytest.fixture
def logged_in(client: TestClient) -> TestClient:
    login(client)
    return client


def test_tc147_eml_stays_unread_and_its_body_reaches_both_extractors(
    logged_in: TestClient, engine: Engine, tmp_path: Path
) -> None:
    ctx = start_run(engine, new_case(logged_in, "メールの本文", [MAIL]), tmp_path)
    mail_id = docs(ctx)[MAIL.name]["doc_id"]

    expand_eml(ctx, mail_id)

    listed = docs(ctx)
    assert listed[MAIL.name]["status"] == "未読込"  # TOOL-05 は .eml の読込状態を変えない
    subagents = Recording(ctx)
    control = RunControl(engine, ctx.run_id, RunLimits(), threading.Event())
    harness = Harness(ctx, control, TraceWriter(tmp_path / "t.jsonl"), subagents)
    unread = [d["doc_id"] for d in listed.values() if d["status"] == "未読込"]

    asyncio.run(harness.extract_documents(unread))

    mail = subagents.payloads[MAIL.name]
    book = subagents.payloads["ItemList_N.xlsx"]
    assert (mail["kind"], mail["pages"], mail["sheets"]) == ("eml", None, None)
    assert any("受注後 10 週" in line["text"] for line in mail["body_lines"])
    assert (book["kind"], book["sheets"]) == ("xlsx", ["Item List"])
    assert book["parent"]["doc_id"] == mail_id
    assert book["parent"]["body_lines"] == mail["body_lines"]
    assert "parent" not in mail and "body_lines" not in book
    assert {d["status"] for d in list_documents(ctx) if d["kind"] != "attachment_unsupported"} == {
        "読込済"
    }


def test_tc147_a_value_taken_from_the_body_cites_the_eml(
    logged_in: TestClient, engine: Engine, tmp_path: Path
) -> None:
    ctx = start_run(engine, new_case(logged_in, "本文の引用元", [MAIL]), tmp_path)
    mail_id = docs(ctx)[MAIL.name]["doc_id"]
    expand_eml(ctx, mail_id)
    book_id = docs(ctx)["ItemList_N.xlsx"]["doc_id"]
    start_reading(ctx, book_id)
    deliv = {"doc_id": mail_id, "location": "本文 6 行目", "text": "納期は受注後 10 週"}

    extract_rows(
        ctx,
        book_id,
        [{"row_key": "1", "items": {"deliv": {"value": "ARO 10 weeks", "sources": [deliv]}}}],
    )

    result = validate_workspace(ctx)
    assert {r["item"]: r["judge"] for r in result["results"]}["deliv"] == "ok"


def row(doc_id: str, od: str, wt: str) -> dict[str, Any]:
    values = {
        "std": "API 5L",
        "grade": "X52",
        "od": od,
        "wt": wt,
        "qty": "1",
        "deliv": "ARO 1 weeks",
    }
    return {
        "row_key": od,
        "items": {
            name: {"value": value, "sources": [{"doc_id": doc_id, "location": f"{od} {name}"}]}
            for name, value in values.items()
        },
    }


def numbering(ctx: RunContext) -> list[tuple[int, str]]:
    from sqlalchemy import text

    with ctx.engine.connect() as connection:
        rows = connection.execute(
            text(
                "SELECT l.line_no, f.value FROM item_lines l JOIN line_fields f"
                " ON f.item_line_id = l.id AND f.field_name = 'od'"
                " WHERE l.run_id = :r ORDER BY l.line_no"
            ),
            {"r": ctx.run_id},
        ).all()
    return [(n, v) for n, v in rows]


@pytest.mark.parametrize("pdf_first", [True, False])
def test_tc148_numbers_follow_document_order_not_save_order(
    logged_in: TestClient, engine: Engine, tmp_path: Path, pdf_first: bool
) -> None:
    ctx = start_run(engine, new_case(logged_in, f"番号 {pdf_first}", [BOOK, SPEC]), tmp_path)
    ids = docs(ctx)
    book, pdf = ids[BOOK.name]["doc_id"], ids[SPEC.name]["doc_id"]
    for doc in (book, pdf):
        start_reading(ctx, doc)
    book_rows = [
        row(book, "114.30", "6.02"),
        row(book, "168.30", "7.11"),
        row(book, "219.10", "8.18"),
    ]
    pdf_rows = [
        row(pdf, "168.30", "7.11"),
        row(pdf, "273.10", "9.27"),
    ]  # 1 行目は Excel の 2 行目と同じ品目
    saves = (
        [(pdf, pdf_rows), (book, book_rows)] if pdf_first else [(book, book_rows), (pdf, pdf_rows)]
    )
    for doc, rows in saves:
        extract_rows(ctx, doc, rows)

    validate_workspace(ctx)

    # 登録順（Excel → PDF）、書類の中は保存した順。まとめた行は Excel の 2 行目の位置
    assert numbering(ctx) == [(1, "114.30"), (2, "168.30"), (3, "219.10"), (4, "273.10")]
    validate_workspace(ctx)
    assert numbering(ctx) == [(1, "114.30"), (2, "168.30"), (3, "219.10"), (4, "273.10")]


def test_tc149_page_to_beyond_the_last_page_is_cut_and_page_from_beyond_is_refused(
    logged_in: TestClient, engine: Engine, tmp_path: Path
) -> None:
    ctx = start_run(engine, new_case(logged_in, "ページの範囲", [SPEC]), tmp_path)
    pdf = docs(ctx)[SPEC.name]["doc_id"]

    pages = read_pdf_text(ctx, pdf, 1, 10)

    assert [p["page"] for p in pages] == [1, 2]
    with pytest.raises(ToolError) as error:
        read_pdf_text(ctx, pdf, 3, 3)
    assert error.value.code == "INVALID_ARGUMENT"


@tool("fail", "いつもエラーを返す", {"x": str})
async def fail(args: dict[str, Any]) -> dict[str, Any]:
    return {"content": [{"type": "text", "text": "INVALID_ARGUMENT: だめ"}], "is_error": True}


@tool("echo", "受け取った文字列を返す", {"x": str})
async def echo(args: dict[str, Any]) -> dict[str, Any]:
    return {"content": [{"type": "text", "text": args["x"]}]}


def test_tc150_a_failed_call_has_its_result_in_the_trace(tmp_path: Path) -> None:
    trace = TraceWriter(tmp_path / "run.jsonl")
    tools = [fail, echo]
    runner = StubRunner(
        [StubStep.call("echo", {"x": "a"}), StubStep.call("fail", {"x": "b"})], tools
    )

    asyncio.run(
        run_agent("go", tools=tools, system_prompt="s", model="m", trace=trace, runner=runner)
    )

    records = [
        json.loads(line) for line in (tmp_path / "run.jsonl").read_text("utf-8").splitlines()
    ]
    calls = [r for r in records if r["kind"] == "tool_call"]
    results = [r for r in records if r["kind"] == "tool_result"]
    assert len(calls) == len(results) == 2
    failed = next(r for r in results if r["tool"].endswith("__fail"))
    assert failed["is_error"] is True and "INVALID_ARGUMENT: だめ" in failed["error"]

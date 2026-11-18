"""機密情報の伏せ字（EVAL-14〜EVAL-16、F-18、GR-12, GR-13、ADR-011）。TC-155〜TC-159。

本物の AG-01 を組み立て、LLM だけをスクリプトに差し替える。書類は顧客名と価格を含む架空のもの。
"""

import io
import json
import uuid
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest
from claude_agent_sdk import SdkMcpTool
from fastapi.testclient import TestClient
from openpyxl import Workbook
from sqlalchemy import Engine, text

from app.agent.client import Runner
from app.agent.masking import ToolOutputMasker
from app.agent.orchestrator import make_ag01
from tests.eval.test_eval_stub import finished, scalar, trace_of
from tests.helpers.llm import Llm, ScriptRunner
from tests.helpers.stub_scripts import NORMAL, Scripts, extract

pytestmark = pytest.mark.stub

CUSTOMER = "EPC-P Engineering"
FIELDS = ["desc", "std", "grade", "od", "wt", "len", "end", "qty", "unit", "deliv", "rem"]


def item_list() -> bytes:
    """5 行目に品目 1 行。M 列は見出し「単価」の価格の列（Item List の対象外）。"""
    book = Workbook()
    sheet = book.active
    assert sheet is not None
    sheet.title = "Item List"
    for index, name in enumerate(FIELDS):
        sheet.cell(row=4, column=2 + index, value=name)
    sheet.cell(row=4, column=13, value="単価")
    values = ["SMLS PIPE", "API 5L", "X52", "168.3", "7.11", "6000", "BE", "120", "pcs"]
    values += ["2027-02-15", f"{CUSTOMER} 向け US$ 1,250.00"]
    for index, value in enumerate(values):
        sheet.cell(row=5, column=2 + index, value=value)
    sheet.cell(row=5, column=13, value="980")
    buffer = io.BytesIO()
    book.save(buffer)
    return buffer.getvalue()


def mail() -> bytes:
    body = (
        "ＥＰＣ－Ｐ ＥＮＧＩＮＥＥＲＩＮＧ 調達部です。\r\n"
        "Unit Price: US$ 1,250.00\r\n"
        "予算 ¥120,000 以内でお願いします。\r\n"
    )
    return (
        "From: buyer@example.com\r\nTo: sales@example.com\r\nSubject: RFQ\r\n"
        "MIME-Version: 1.0\r\nContent-Type: text/plain; charset=utf-8\r\n\r\n" + body
    ).encode("utf-8")


def recording(scripts: Scripts, seen: list[tuple[str, dict[str, Any]]]) -> Any:
    def factory(role: str, tools: list[SdkMcpTool[Any]], payload: dict[str, Any]) -> Runner:
        seen.append((role, payload))
        script = scripts[role]
        if role == "orchestrator":
            return ScriptRunner(script, tools, 10)

        async def run(llm: Llm) -> None:
            await script(llm, payload)

        return ScriptRunner(run, tools, 10)

    return make_ag01("stub", factory)


def start(client: TestClient, customers: list[str]) -> tuple[str, str]:
    case_id: str = client.post(
        "/api/v1/cases",
        json={
            "name": f"伏せ字の案件 {uuid.uuid4().hex[:4]}",
            "received_date": "2026-11-18",
            "customer_names": customers,
        },
    ).json()["case"]["id"]
    uploaded = client.post(
        f"/api/v1/cases/{case_id}/documents",
        data={"version": "1"},
        files=[
            ("files", (f"ItemList_{CUSTOMER}.xlsx", item_list())),
            ("files", ("RFQ.eml", mail())),
        ],
    )
    assert uploaded.status_code == 201, uploaded.text
    version = client.get(f"/api/v1/cases/{case_id}").json()["case"]["version"]
    response = client.post(f"/api/v1/cases/{case_id}/runs", json={"version": version})
    assert response.status_code == 202, response.text
    return case_id, response.json()["run_id"]


def add_example_from_another_case(client: TestClient, engine: Engine) -> None:
    source: str = client.post(
        "/api/v1/cases",
        json={
            "name": f"例の元 {uuid.uuid4().hex[:4]}",
            "received_date": "2026-11-18",
            "customer_names": ["Old Client Ltd"],
        },
    ).json()["case"]["id"]
    with engine.begin() as connection:
        connection.execute(
            text(
                "INSERT INTO correction_examples (id, case_id, user_id, field_name, before_value,"
                " after_value, reason, created_at) VALUES (:id, :c,"
                " (SELECT id FROM users LIMIT 1), 'rem', 'Old Client Ltd 宛', '¥3,000', :r, :t)"
            ),
            {
                "id": uuid.uuid4(),
                "c": source,
                "r": "OLD CLIENT LTD の図面で確認",
                "t": datetime.now(UTC),
            },
        )


def everything_sent(tmp_path: Path, run_id: str, seen: list[tuple[str, dict[str, Any]]]) -> str:
    """トレース全体と、サブエージェントへの入力（LLM に文字として渡ったもの）。"""
    trace = json.dumps(trace_of(tmp_path, run_id), ensure_ascii=False)
    inputs = json.dumps([payload for _, payload in seen], ensure_ascii=False)
    return trace + inputs


def test_tc155_tc156_customer_names_and_prices_do_not_reach_the_llm(
    make_client: Callable[..., TestClient], engine: Engine, tmp_path: Path
) -> None:
    seen: list[tuple[str, dict[str, Any]]] = []
    client = make_client(recording(NORMAL, seen))
    add_example_from_another_case(client, engine)

    case_id, run_id = start(client, [CUSTOMER])

    assert finished(client, case_id)["case"]["status"] == "確認中"
    sent = everything_sent(tmp_path, run_id, seen)
    for raw in (
        CUSTOMER,
        "ＥＰＣ－Ｐ",
        "US$ 1,250.00",
        "¥120,000",
        '"980"',
        "Old Client",
        "¥3,000",
    ):
        assert raw not in sent, raw
    assert "[CLIENT_A]" in sent
    assert "[PRICE_1]" in sent
    assert "[CLIENT_EXAMPLE]" in sent and "[PRICE_EXAMPLE]" in sent
    for kept in ('"120"', '"168.3"', '"7.11"', "2027-02-15"):  # 数量・寸法・納期は伏せない
        assert kept in sent, kept


def test_tc157_tokens_are_restored_when_saved(
    make_client: Callable[..., TestClient], engine: Engine, tmp_path: Path
) -> None:
    client = make_client(recording(NORMAL, []))

    case_id, _ = start(client, [CUSTOMER])
    finished(client, case_id)

    remark = f"{CUSTOMER} 向け US$ 1,250.00"
    assert scalar(engine, "SELECT value FROM line_fields WHERE field_name = 'rem'") == remark
    assert (
        scalar(
            engine,
            "SELECT c.text_snippet FROM field_citations c"
            " JOIN line_fields f ON f.id = c.line_field_id"
            " WHERE f.field_name = 'rem'",
        )
        == remark
    )
    lines = client.get(f"/api/v1/cases/{case_id}/items").json()["lines"]
    assert next(f for f in lines[0]["fields"] if f["field_name"] == "rem")["value"] == remark


def test_tc158_raw_values_in_arguments_are_denied_and_the_run_goes_on(
    make_client: Callable[..., TestClient], engine: Engine, tmp_path: Path
) -> None:
    async def leaking_extract(llm: Llm, payload: dict[str, Any]) -> None:
        if payload["kind"] == "xlsx":
            for leaked in (f"{CUSTOMER} 向け", "¥120,000"):
                denied = await llm.call(
                    "save_rows",
                    {
                        "doc_id": payload["doc_id"],
                        "rows": [{"row_key": "x", "items": {"rem": {"value": leaked}}}],
                    },
                )
                assert "error" in denied
        await extract(llm, payload)

    client = make_client(recording({**NORMAL, "extractor": leaking_extract}, []))

    case_id, run_id = start(client, [CUSTOMER])

    assert finished(client, case_id)["case"]["status"] == "確認中"
    trace = trace_of(tmp_path, run_id)
    denied = [r for r in trace if r["kind"] == "tool_denied"]
    assert len(denied) == 2
    assert all("拒みました" in r["reason"] for r in denied)
    text_of_trace = json.dumps(trace, ensure_ascii=False)
    assert CUSTOMER not in text_of_trace and "¥120,000" not in text_of_trace
    assert scalar(engine, "SELECT count(*) FROM item_lines") == 1  # 拒んだ行は保存されない


def test_tc159_a_masking_error_stops_the_run_without_passing_the_output(
    make_client: Callable[..., TestClient],
    engine: Engine,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def broken(self: ToolOutputMasker, tool_name: str, tool_input: Any, output: Any) -> Any:
        raise RuntimeError("伏せる処理のエラー（差し込み）")

    monkeypatch.setattr(ToolOutputMasker, "mask", broken)
    seen_by_llm: list[Any] = []

    async def orchestrate(llm: Llm) -> None:
        seen_by_llm.append(await llm.call("list_documents", {}))
        await llm.say("一覧を見ました")

    client = make_client(recording({**NORMAL, "orchestrator": orchestrate}, []))

    case_id, run_id = start(client, [CUSTOMER])
    detail = finished(client, case_id)

    assert detail["case"]["status"] == "失敗"
    assert detail["current_run"]["failure_code"] == "MASKING_FAILED"
    assert CUSTOMER not in json.dumps(seen_by_llm, ensure_ascii=False)  # 伏せていない出力は渡らない
    trace = trace_of(tmp_path, run_id)
    results = [r for r in trace if r["kind"] == "tool_result"]
    assert results and all("output" not in r for r in results)
    assert not [r for r in trace if r["kind"] == "text"]  # 止まったあとのメッセージは無い
    assert scalar(engine, "SELECT count(*) FROM item_lines") == 0  # 作業領域は捨てる


def test_tc155_customer_names_in_tool_errors_are_masked_too(
    make_client: Callable[..., TestClient], engine: Engine, tmp_path: Path
) -> None:
    """エラーを返したツールの文（ファイル名）も伏せてから渡す（レビューの指摘 1）。

    LLM が受け取る文とトレースの両方を確かめる。
    """
    errors: list[Any] = []

    async def wrong_reader(llm: Llm, payload: dict[str, Any]) -> None:
        if payload["kind"] == "xlsx":  # .xlsx を PDF として読む → ファイル名の入ったエラー
            errors.append(
                await llm.call(
                    "read_pdf_text", {"doc_id": payload["doc_id"], "page_from": 1, "page_to": 1}
                )
            )
        await extract(llm, payload)

    client = make_client(recording({**NORMAL, "extractor": wrong_reader}, []))

    case_id, run_id = start(client, [CUSTOMER])

    assert finished(client, case_id)["case"]["status"] == "確認中"
    assert errors and "error" in errors[0]
    assert "[CLIENT_A]" in errors[0]["error"]
    assert CUSTOMER not in json.dumps(errors, ensure_ascii=False)
    assert CUSTOMER not in json.dumps(trace_of(tmp_path, run_id), ensure_ascii=False)

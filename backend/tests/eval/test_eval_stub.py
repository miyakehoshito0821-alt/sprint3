"""評価・スタブ（03-agent.md EVAL-06〜EVAL-12、09-verification.md）。
AG-01 を本物の組み立てで動かし、
LLM だけを手順を書いたスタブに差し替える。

TC-026, TC-027, TC-040, TC-041, TC-043, TC-045, TC-048, TC-070〜TC-072, TC-096, TC-105,
TC-116〜TC-122。
"""

import asyncio
import json
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, text

from app.agent.guardrails import RunLimits
from tests.fixtures.generate import FIXTURES_DIR
from tests.helpers.llm import ApiError, Llm
from tests.helpers.runs import new_case
from tests.helpers.stub_scripts import (
    NORMAL,
    ag01,
    reread_fixing,
)

pytestmark = pytest.mark.stub

SAMPLES = FIXTURES_DIR / "samples"
SPECIAL = FIXTURES_DIR / "special"


# ---------------------------------------------------------------- 準備


def wait_until(check: Callable[[], Any], seconds: float = 20.0) -> Any:
    deadline = time.monotonic() + seconds
    while True:
        result = check()
        if result:
            return result
        if time.monotonic() >= deadline:
            raise AssertionError("時間内に期待した状態になりませんでした")
        time.sleep(0.05)


def run_case(client: TestClient, name: str, files: list[Path]) -> tuple[str, str]:
    case_id = new_case(client, name, files)
    version = client.get(f"/api/v1/cases/{case_id}").json()["case"]["version"]
    response = client.post(f"/api/v1/cases/{case_id}/runs", json={"version": version})
    assert response.status_code == 202, response.text
    return case_id, response.json()["run_id"]


def finished(client: TestClient, case_id: str) -> dict[str, Any]:
    def done() -> Any:
        body = client.get(f"/api/v1/cases/{case_id}").json()
        return body["case"]["status"] != "実行中" and body

    detail: dict[str, Any] = wait_until(done)
    return detail


def trace_of(tmp_path: Path, run_id: str) -> list[dict[str, Any]]:
    path = tmp_path / "traces" / f"{run_id}.jsonl"
    return [json.loads(line) for line in path.read_text("utf-8").splitlines()]


def tool_calls(trace: list[dict[str, Any]]) -> list[str]:
    return [r["tool"].rsplit("__", 1)[-1] for r in trace if r["kind"] == "tool_call"]


def scalar(engine: Engine, sql: str, **params: Any) -> Any:
    with engine.connect() as connection:
        return connection.execute(text(sql), params).scalar_one()


# ---------------------------------------------------------------- 正常


def test_tc040_tc041_tc070_tc071_tc105_a_normal_run_with_refinement(
    make_client: Callable[..., TestClient], engine: Engine, tmp_path: Path
) -> None:
    scripts = {**NORMAL, "rereader": reread_fixing({"X52": "B"})}
    client = make_client(ag01(scripts))
    files = [
        SAMPLES / "05" / "ItemList_P-Refinery.xlsx",
        SAMPLES / "05" / "TechSpec_P-Refinery.pdf",
    ]
    case_id, run_id = run_case(client, "評価の正常", files)

    detail = finished(client, case_id)

    assert detail["case"]["status"] == "確認中"
    run = detail["current_run"]
    assert (run["id"], run["status"], run["phase"]) == (run_id, "成功", "完了")
    assert run["refine_rounds"] == 2 and run["auto_fixed_count"] == 1
    assert run["warn_count"] > 0  # 2 巡で解消しない項目は残る（TC-041）
    fixed = scalar(
        engine,
        "SELECT auto_fixed_from || ' -> ' || value || ' / ' || auto_fix_reason FROM line_fields f"
        " JOIN item_lines l ON l.id = f.item_line_id"
        " WHERE l.run_id = :r AND f.auto_fixed_from IS NOT NULL",
        r=run_id,
    )
    assert fixed == "X52 -> B / 原本を読み直すと B"  # 自動修正の印・修正前後・理由（TC-040）
    trace = trace_of(tmp_path, run_id)
    assert list((tmp_path / "traces").glob(f"{run_id}*")) == [
        tmp_path / "traces" / f"{run_id}.jsonl"
    ]
    calls = tool_calls(trace)
    assert len(calls) == scalar(engine, "SELECT tool_calls FROM runs WHERE id = :r", r=run_id)
    assert {"extract_documents", "save_rows", "refine_once", "correct_item", "finish"} <= set(calls)
    kinds = {r["kind"] for r in trace}
    assert {
        "thinking",
        "text",
        "tool_call",
        "tool_result",
        "subagent_started",
        "subagent_finished",
    } <= kinds  # N-09（TC-105）
    # 抽出は書類 2 つ。再読は、未解消の項目の引用元がすべて Excel なので 1 巡に 1 つ
    assert sum(r["kind"] == "subagent_started" for r in trace) == 2 + 2


def test_tc147_an_eml_case_reads_the_body_and_finishes(
    make_client: Callable[..., TestClient], engine: Engine
) -> None:
    """Checkpoint C のサンプル 04 の不合格（.eml が読込済にならず失敗）を再現しない（ADR-009）。"""
    client = make_client(ag01(NORMAL))
    case_id, run_id = run_case(client, "メール", [SAMPLES / "04" / "RFQ_N-GasPlant.eml"])

    detail = finished(client, case_id)

    assert detail["case"]["status"] == "確認中", detail["current_run"]
    states = {d["file_name"]: d["read_status"] for d in detail["documents"]}
    assert states == {
        "RFQ_N-GasPlant.eml": "読込済",
        "ItemList_N.xlsx": "読込済",
        "Drawing_Notes.docx": "スキップ",
    }
    delivs = scalar(
        engine,
        "SELECT string_agg(DISTINCT f.value, ',') FROM line_fields f JOIN item_lines l"
        " ON l.id = f.item_line_id WHERE l.run_id = :r AND f.field_name = 'deliv'",
        r=run_id,
    )
    assert delivs == "ARO 10 weeks"


def test_tc026_tc116_a_case_without_items_ends_as_no_items(
    make_client: Callable[..., TestClient],
) -> None:
    client = make_client(ag01(NORMAL))
    case_id, _ = run_case(client, "品目なし", [SPECIAL / "no_items.pdf"])

    detail = finished(client, case_id)

    assert detail["case"]["status"] == "確認中" and detail["case"]["no_items"] is True
    assert detail["current_run"]["status"] == "品目なし"


# ---------------------------------------------------------------- 異常


def test_tc043_tc096_tc117_an_unreadable_pdf_stops_the_run(
    make_client: Callable[..., TestClient], engine: Engine, tmp_path: Path
) -> None:
    client = make_client(ag01(NORMAL))
    files = [SAMPLES / "01" / "ItemList_K-Plant_Piping.xlsx", SPECIAL / "broken.pdf"]
    case_id, run_id = run_case(client, "壊れた PDF", files)

    detail = finished(client, case_id)

    run = detail["current_run"]
    assert detail["case"]["status"] == "失敗"
    assert (run["failure_code"], run["failure_detail"]) == ("FILE_UNREADABLE", "broken.pdf")
    states = {d["file_name"]: d["read_status"] for d in detail["documents"]}
    assert states["broken.pdf"] == "読込失敗"  # ADR-005（TC-096）
    assert scalar(engine, "SELECT count(*) FROM item_lines WHERE run_id = :r", r=run_id) == 0
    calls = tool_calls(trace_of(tmp_path, run_id))
    assert "validate" not in calls and "finish" not in calls  # FILE_UNREADABLE の直後に止まる


def test_tc027_tc118_more_than_200_rows_fails_with_row_limit(
    make_client: Callable[..., TestClient], engine: Engine
) -> None:
    client = make_client(ag01(NORMAL))
    case_id, run_id = run_case(client, "201 行", [SPECIAL / "rows_201.xlsx"])

    detail = finished(client, case_id)

    assert detail["current_run"]["failure_code"] == "ROW_LIMIT"
    assert scalar(engine, "SELECT count(*) FROM item_lines WHERE run_id = :r", r=run_id) == 0


async def slow(llm: Llm) -> None:
    await llm.call("list_documents", {})
    for _ in range(400):
        await llm.say("考えています")
        await asyncio.sleep(0.02)


def test_tc045_tc072_tc119_cancel_stops_and_the_trace_remains(
    make_client: Callable[..., TestClient], tmp_path: Path
) -> None:
    client = make_client(ag01({**NORMAL, "orchestrator": slow}))
    case_id, run_id = run_case(client, "中止", [SAMPLES / "01" / "ItemList_K-Plant_Piping.xlsx"])
    wait_until(lambda: (tmp_path / "traces" / f"{run_id}.jsonl").exists())

    cancelled = client.post(f"/api/v1/cases/{case_id}/runs/current/cancel")

    assert cancelled.status_code == 200, cancelled.text
    assert cancelled.json()["run"]["failure_code"] == "CANCELLED"
    trace = trace_of(tmp_path, run_id)  # 中止した実行にもトレースが残る（TC-072）
    assert tool_calls(trace) == ["list_documents"]
    assert trace[-1]["kind"] == "run_failed"
    version = client.get(f"/api/v1/cases/{case_id}").json()["case"]["version"]
    again = client.post(f"/api/v1/cases/{case_id}/runs", json={"version": version})
    assert again.status_code == 202  # すぐ再実行できる（TC-045）


async def api_error(llm: Llm) -> None:
    await llm.call("list_documents", {})
    raise ApiError


def test_tc043_tc120_an_llm_api_error_fails_the_run(
    make_client: Callable[..., TestClient],
) -> None:
    client = make_client(ag01({**NORMAL, "orchestrator": api_error}))
    case_id, _ = run_case(client, "API のエラー", [SAMPLES / "01" / "ItemList_K-Plant_Piping.xlsx"])

    assert finished(client, case_id)["current_run"]["failure_code"] == "LLM_API_ERROR"


def test_tc043_tc121_a_run_over_the_time_limit_fails_with_timeout(
    make_client: Callable[..., TestClient],
) -> None:
    limits = RunLimits(timeout_seconds=1.0)
    client = make_client(ag01({**NORMAL, "orchestrator": slow}), limits)
    case_id, _ = run_case(client, "10 分", [SAMPLES / "01" / "ItemList_K-Plant_Piping.xlsx"])

    assert finished(client, case_id)["current_run"]["failure_code"] == "TIMEOUT"


async def call_forever(llm: Llm) -> None:
    for _ in range(400):
        await llm.call("list_documents", {})


def test_tc048_tc122_three_hundred_tool_calls_stop_the_run(
    make_client: Callable[..., TestClient], engine: Engine
) -> None:
    client = make_client(ag01({**NORMAL, "orchestrator": call_forever}))
    case_id, run_id = run_case(client, "300 回", [SAMPLES / "01" / "ItemList_K-Plant_Piping.xlsx"])

    assert finished(client, case_id)["current_run"]["failure_code"] == "TOOL_CALL_LIMIT"
    assert scalar(engine, "SELECT tool_calls FROM runs WHERE id = :r", r=run_id) == 300


async def big_tokens(llm: Llm) -> None:
    for _ in range(5):
        await llm.say("長い応答", tokens=700_000)


def test_tc048_tc122_two_million_tokens_stop_the_run(
    make_client: Callable[..., TestClient], engine: Engine
) -> None:
    client = make_client(ag01({**NORMAL, "orchestrator": big_tokens}))
    case_id, run_id = run_case(client, "200 万", [SAMPLES / "01" / "ItemList_K-Plant_Piping.xlsx"])

    assert finished(client, case_id)["current_run"]["failure_code"] == "TOKEN_LIMIT"
    assert scalar(engine, "SELECT tokens_total FROM runs WHERE id = :r", r=run_id) == 2_100_000

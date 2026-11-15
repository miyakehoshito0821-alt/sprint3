"""TOOL-13 抽出を頼む、TOOL-14 自己修正の 1 巡を頼む（03-agent.md、GR-10, GR-11、ADR-008）。

TC-145, TC-146。サブエージェントは、同時に動いている数を数えるスタブに置き換える。
"""

import asyncio
import threading
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, text

from app.agent.control import RunControl
from app.agent.guardrails import RunLimits
from app.agent.harness import Harness
from app.agent.tools.context import RunContext, ToolError
from app.agent.tools.documents import list_documents
from app.agent.tools.save import correct_item, extract_rows, mark_document
from app.agent.tools.validate import validate_workspace
from app.agent.trace import TraceWriter
from tests.fixtures.generate import FIXTURES_DIR
from tests.helpers.runs import new_case, start_reading, start_run
from tests.integration.conftest import login

SAMPLES = FIXTURES_DIR / "samples"
SIX = [
    SAMPLES / "01" / "ItemList_K-Plant_Piping.xlsx",
    SAMPLES / "02" / "RFQ_L-Pipeline_Spec.pdf",
    SAMPLES / "03" / "RFQ_M-Scan.pdf",
    SAMPLES / "05" / "ItemList_P-Refinery.xlsx",
    SAMPLES / "05" / "TechSpec_P-Refinery.pdf",
    FIXTURES_DIR / "special" / "no_items.pdf",
]


class CountingSubagents:
    """サブエージェントの代わり。同時に動いている数の最大を数える。"""

    def __init__(self, ctx: RunContext, on_run: Any = None) -> None:
        self.ctx = ctx
        self.running = 0
        self.peak = 0
        self.calls: list[tuple[str, dict[str, Any]]] = []
        self.on_run = on_run

    async def __call__(self, role: str, payload: dict[str, Any]) -> None:
        self.calls.append((role, payload))
        self.running += 1
        self.peak = max(self.peak, self.running)
        await asyncio.sleep(0.05)
        if self.on_run is not None:
            self.on_run(role, payload)
        elif role == "extractor":
            mark_document(self.ctx, payload["doc_id"], "読込済")
        self.running -= 1


def harness_for(ctx: RunContext, tmp_path: Path, subagents: CountingSubagents) -> Harness:
    control = RunControl(ctx.engine, ctx.run_id, RunLimits(), threading.Event())
    trace = TraceWriter(tmp_path / f"{ctx.run_id}.jsonl")
    return Harness(ctx, control, trace, subagents)


def docs(ctx: RunContext) -> dict[str, str]:
    return {d["file_name"]: d["doc_id"] for d in list_documents(ctx)}


@pytest.fixture
def ctx(client: TestClient, engine: Engine, tmp_path: Path) -> RunContext:
    login(client)
    return start_run(engine, new_case(client, "サブエージェントの案件", SIX), tmp_path)


def test_tc145_extraction_runs_at_most_four_subagents_at_once(
    ctx: RunContext, tmp_path: Path
) -> None:
    subagents = CountingSubagents(ctx)
    harness = harness_for(ctx, tmp_path, subagents)
    doc_ids = list(docs(ctx).values())

    result = asyncio.run(harness.extract_documents(doc_ids))

    assert subagents.peak == 4
    assert sorted(r["doc_id"] for r in result["results"]) == sorted(doc_ids)
    assert {r["status"] for r in result["results"]} == {"読込済"}
    assert {r["rows_saved"] for r in result["results"]} == {0}
    assert all(role == "extractor" for role, _ in subagents.calls)
    trace = (tmp_path / f"{ctx.run_id}.jsonl").read_text("utf-8")
    assert trace.count('"subagent_started"') == 6 and trace.count('"subagent_finished"') == 6


def test_tc145_rows_saved_counts_the_lines_the_subagent_wrote(
    ctx: RunContext, tmp_path: Path
) -> None:
    book = docs(ctx)[SIX[0].name]

    def extract(role: str, payload: dict[str, Any]) -> None:
        items = {"od": {"value": "168.30", "sources": [{"doc_id": book, "location": "A5"}]}}
        extract_rows(
            ctx, book, [{"row_key": "1", "items": items}, {"row_key": "2", "items": items}]
        )
        mark_document(ctx, book, "読込済")

    harness = harness_for(ctx, tmp_path, CountingSubagents(ctx, extract))

    result = asyncio.run(harness.extract_documents([book]))

    assert result == {"results": [{"doc_id": book, "status": "読込済", "rows_saved": 2}]}


def test_tc145_documents_that_are_not_unread_are_refused_and_nothing_runs(
    ctx: RunContext, tmp_path: Path
) -> None:
    ids = docs(ctx)
    read = ids[SIX[0].name]
    start_reading(ctx, read)
    mark_document(ctx, read, "読込済")
    subagents = CountingSubagents(ctx)
    harness = harness_for(ctx, tmp_path, subagents)

    with pytest.raises(ToolError) as error:
        asyncio.run(harness.extract_documents([ids[SIX[1].name], read]))
    with pytest.raises(ToolError) as empty:
        asyncio.run(harness.extract_documents([]))

    assert error.value.code == "INVALID_ARGUMENT"
    assert empty.value.code == "INVALID_ARGUMENT"
    assert subagents.calls == []
    assert {d["status"] for d in list_documents(ctx) if d["doc_id"] != read} == {"未読込"}


def open_workspace(ctx: RunContext) -> list[str]:
    """3 書類から 1 行ずつ、グレードが規格に無い（警告）別々の品目の行を作り、検証をかける。"""
    ids = docs(ctx)
    row_ids = []
    sizes = [("168.30", "7.11"), ("219.10", "8.18"), ("114.30", "6.02")]  # 別の品目（まとめない）
    for path, (od, wt) in zip(SIX[:3], sizes, strict=True):
        doc = ids[path.name]
        start_reading(ctx, doc)
        items = {
            name: {"value": value, "sources": [{"doc_id": doc, "location": f"{path.name} A5"}]}
            for name, value in {
                "std": "API 5L",
                "grade": "X99",
                "od": od,
                "wt": wt,
                "qty": "1",
                "deliv": "2027-01-01",
            }.items()
        }
        row_ids += extract_rows(ctx, doc, [{"row_key": "1", "items": items}])["row_ids"]
        mark_document(ctx, doc, "読込済")
    validate_workspace(ctx)
    return row_ids


def test_tc146_refine_runs_per_source_document_and_counts_rounds(
    ctx: RunContext, engine: Engine, tmp_path: Path
) -> None:
    row_ids = open_workspace(ctx)

    def reread(role: str, payload: dict[str, Any]) -> None:
        item = payload["items"][0]
        if item["row_id"] == row_ids[0]:  # 1 つの書類でだけ、原本に根拠が見つかった
            source = dict(item["sources"][0])
            correct_item(ctx, item["row_id"], "grade", "X52", source, "原本は X52")

    subagents = CountingSubagents(ctx, reread)
    harness = harness_for(ctx, tmp_path, subagents)

    first = asyncio.run(harness.refine_once())
    second = asyncio.run(harness.refine_once())

    assert first == {"round": 1, "corrected": 1, "unchanged": 2}
    assert second == {"round": 2, "corrected": 0, "unchanged": 3}  # 判定はまだかけ直していない
    assert [role for role, _ in subagents.calls] == ["rereader"] * 6
    assert len({p["doc_id"] for _, p in subagents.calls[:3]}) == 3  # 引用元の書類ごとに 1 つ
    with engine.connect() as connection:
        rounds = connection.execute(
            text("SELECT refine_rounds FROM runs WHERE id = :r"), {"r": ctx.run_id}
        ).scalar_one()
    assert rounds == 2


def test_tc146_the_third_round_is_refused(ctx: RunContext, engine: Engine, tmp_path: Path) -> None:
    open_workspace(ctx)
    subagents = CountingSubagents(ctx, lambda role, payload: None)
    harness = harness_for(ctx, tmp_path, subagents)
    asyncio.run(harness.refine_once())
    asyncio.run(harness.refine_once())
    calls = len(subagents.calls)

    with pytest.raises(ToolError) as error:
        asyncio.run(harness.refine_once())

    assert error.value.code == "REFINE_LIMIT"
    assert len(subagents.calls) == calls
    with engine.connect() as connection:
        rounds = connection.execute(
            text("SELECT refine_rounds FROM runs WHERE id = :r"), {"r": ctx.run_id}
        ).scalar_one()
    assert rounds == 2


def test_refine_passes_each_open_item_with_its_reason_and_sources(
    ctx: RunContext, tmp_path: Path
) -> None:
    open_workspace(ctx)
    subagents = CountingSubagents(ctx, lambda role, payload: None)

    asyncio.run(harness_for(ctx, tmp_path, subagents).refine_once())

    payload = subagents.calls[0][1]
    item = payload["items"][0]
    assert set(item) == {"row_id", "item", "value", "reason", "sources"}
    assert item["item"] == "grade" and item["value"] == "X99"
    assert item["reason"] == "グレード X99 は API 5L にありません"
    assert item["sources"][0]["doc_id"] == payload["doc_id"]

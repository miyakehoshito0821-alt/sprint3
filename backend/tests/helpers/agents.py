"""決まった手順でツールを呼ぶエージェントのスタブ（JOB-01 の器を確かめる。LLM は使わない）。

読み込み → 抽出 → 検証 → 自己修正 の段階を TOOL-11 で報告し、最後に TOOL-12 を呼ぶ。
gated なら段階ごとに止まり、テストが release() するまで待つ（待つあいだも中止・停止を見る）。
"""

import asyncio
import threading
from collections.abc import Callable
from typing import Any

from app.agent.control import RunControl
from app.agent.tools.context import RunContext
from app.agent.tools.documents import list_documents
from app.agent.tools.finish import finish_run
from app.agent.tools.progress import report_progress
from app.agent.tools.readers import read_pdf_text, read_xlsx
from app.agent.tools.save import extract_rows, mark_document
from app.agent.tools.validate import validate_workspace
from app.agent.trace import TraceWriter

ROW = {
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


class ScriptedAgent:
    def __init__(self, gated: bool = False, delay: float = 0.0) -> None:
        self.gated = gated
        self.delay = delay
        self.gate = threading.Semaphore(0)

    def release(self, times: int = 1) -> None:
        for _ in range(times):
            self.gate.release()

    async def _pause(self, control: RunControl) -> None:
        if self.delay:
            await asyncio.sleep(self.delay)
        while self.gated and not self.gate.acquire(timeout=0.02):
            control.check()
            await asyncio.sleep(0)

    @staticmethod
    def _call(control: RunControl, name: str, fn: Callable[..., Any], *args: Any) -> Any:
        control.before_tool(name)
        return fn(*args)

    async def __call__(self, ctx: RunContext, control: RunControl, trace: TraceWriter) -> None:
        call = self._call
        documents = call(control, "list_documents", list_documents, ctx)
        total = len(documents)
        call(control, "report_progress", report_progress, ctx, "読み込み", 0, total, 0, 0, 0, 0)
        await self._pause(control)

        call(control, "report_progress", report_progress, ctx, "抽出", 0, total, 0, 0, 0, 0)
        await self._pause(control)
        for done, document in enumerate(documents, start=1):
            doc_id = document["doc_id"]
            control.start_document(doc_id)
            if document["kind"] == "xlsx":
                call(control, "read_xlsx", read_xlsx, ctx, doc_id, None, None)
                items = {
                    name: {
                        "value": value,
                        "sources": [
                            {"doc_id": doc_id, "location": "Item List!A5", "text": value or ""}
                        ],
                    }
                    for name, value in ROW.items()
                }
                call(
                    control,
                    "extract_rows",
                    extract_rows,
                    ctx,
                    doc_id,
                    [{"row_key": "1", "items": items}],
                )
            elif document["kind"] == "pdf":
                call(control, "read_pdf_text", read_pdf_text, ctx, doc_id, 1, 1)
            call(control, "mark_document", mark_document, ctx, doc_id, "読込済")
            call(control, "report_progress", report_progress, ctx, "抽出", done, total, 0, 0, 0, 0)

        call(control, "report_progress", report_progress, ctx, "検証", total, total, 0, 0, 0, 0)
        await self._pause(control)
        call(control, "validate_workspace", validate_workspace, ctx)

        call(control, "report_progress", report_progress, ctx, "自己修正", total, total, 0, 0, 0, 0)
        await self._pause(control)
        result = call(control, "finish_run", finish_run, ctx)
        trace.write("stub_finished", result=result)

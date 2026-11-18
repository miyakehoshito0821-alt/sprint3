"""TOOL-13 抽出を頼む、TOOL-14 自己修正の 1 巡を頼む（03-agent.md、GR-10, GR-11、ADR-008）。

サブエージェントは、ハーネスが独立したクエリとして起動する（組み込みの Agent ツールは使わない）。
抽出・再読とも同時に 4 つまで、自己修正は 2 巡まで、をここで数えて守る。
"""

import asyncio
import uuid
from collections.abc import Awaitable, Callable
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.agent.control import RunControl, Stop
from app.agent.examples import Example
from app.agent.guardrails import refine_allowed
from app.agent.masking import ExampleMasker, Masker
from app.agent.tools.context import RunContext, ToolError, document_in_run
from app.agent.tools.documents import list_documents
from app.agent.tools.eml import body_lines
from app.agent.tools.workspace import load_lines
from app.agent.trace import TraceWriter
from app.db.models import ItemLine, Run, RunDocument
from app.domain.validation import is_open_field

SubagentRunner = Callable[[str, dict[str, Any]], Awaitable[None]]


class Harness:
    def __init__(
        self,
        ctx: RunContext,
        control: RunControl,
        trace: TraceWriter,
        run_subagent: SubagentRunner,
        examples: list[Example] | None = None,
        masker: Masker | None = None,
        example_customers: dict[uuid.UUID, list[str]] | None = None,
    ) -> None:
        self.ctx = ctx
        self.examples = examples or []
        self.masker = masker
        self.example_customers = example_customers or {}
        self.control = control
        self.trace = trace
        self.run_subagent = run_subagent
        self.slots = asyncio.Semaphore(control.limits.max_concurrent_subagents)

    async def _run(self, role: str, key: str, payload: dict[str, Any]) -> None:
        async with self.slots:
            self.control.check()
            self.trace.write("subagent_started", role=role, key=key)
            try:
                await self.run_subagent(role, self._masked(payload))
            finally:
                self.trace.write("subagent_finished", role=role, key=key)

    async def _run_all(self, jobs: list[tuple[str, str, dict[str, Any]]]) -> None:
        """同時に 4 つまで動かす。1 つが止まれば、残りも止める（TaskGroup）。"""
        try:
            async with asyncio.TaskGroup() as group:
                for role, key, payload in jobs:
                    group.create_task(self._run(role, key, payload))
        except ExceptionGroup as group_error:  # 最初の停止を、包まずにそのまま上げる
            raise group_error.exceptions[0] from None

    # ------------------------------------------------------------- TOOL-13

    def _check_unread(self, doc_ids: list[str]) -> None:
        if not doc_ids or len(set(doc_ids)) != len(doc_ids):
            raise ToolError(
                "INVALID_ARGUMENT", "doc_ids には未読込の書類を 1 つ以上、重ねずに渡します"
            )
        with Session(self.ctx.engine) as session:
            for doc_id in doc_ids:
                document = document_in_run(session, self.ctx, doc_id)
                state = session.get(RunDocument, (self.ctx.run_id, document.id))
                if state is None or state.status != "未読込":
                    status = state.status if state else "—"
                    raise ToolError(
                        "INVALID_ARGUMENT", f"{document.file_name} は {status} です（未読込だけ）"
                    )

    def _extract_payloads(self, doc_ids: list[str]) -> dict[str, dict[str, Any]]:
        """抽出サブエージェントへの入力（ADR-009）。

        書類の形式・ページ数・シート名と、.eml の本文（.eml の添付なら親の本文）。
        """
        listed = {d["doc_id"]: d for d in list_documents(self.ctx)}
        bodies: dict[str, list[dict[str, Any]]] = {}

        def body(doc_id: str) -> list[dict[str, Any]]:
            if doc_id not in bodies:
                bodies[doc_id] = body_lines(self.ctx, doc_id)
            return bodies[doc_id]

        payloads = {}
        for doc_id in doc_ids:
            doc = listed[doc_id]
            payload: dict[str, Any] = {
                key: doc[key] for key in ("doc_id", "file_name", "kind", "pages", "sheets")
            }
            if doc["kind"] == "eml":
                payload["body_lines"] = body(doc_id)
            parent = listed.get(doc["parent_doc_id"] or "")
            if parent is not None and parent["kind"] == "eml":
                payload["parent"] = {
                    "doc_id": parent["doc_id"],
                    "body_lines": body(parent["doc_id"]),
                }
            payload["past_corrections"] = self.past_corrections()
            payloads[doc_id] = payload
        return payloads

    def past_corrections(self) -> list[dict[str, Any]]:
        """抽出・再読サブエージェントに渡す修正の例（R-17-3, R-17-4）。

        例の元の案件の顧客名と価格は [CLIENT_EXAMPLE]・[PRICE_EXAMPLE] にする（ADR-011）。
        """
        corrections = []
        for example in self.examples:
            payload = example.payload()
            names = self.example_customers.get(example.case_id, [])
            if self.masker is not None:
                try:
                    payload = ExampleMasker(names).mask_json(payload)
                except Exception:
                    raise Stop("MASKING_FAILED") from None
            corrections.append(payload)
        return corrections

    def _masked(self, payload: dict[str, Any]) -> dict[str, Any]:
        """サブエージェントへの入力を伏せる（GR-12）。伏せられなければ止める（R-18-6）。"""
        if self.masker is None:
            return payload
        try:
            masked: dict[str, Any] = self.masker.mask_json(payload)
        except Exception:
            raise Stop("MASKING_FAILED") from None
        return masked

    async def extract_documents(self, doc_ids: list[str]) -> dict[str, Any]:
        self._check_unread(doc_ids)
        payloads = self._extract_payloads(doc_ids)
        for doc_id in doc_ids:  # 割り当てた時点で読込中（JOB-01 手順 3）
            self.control.start_document(doc_id)
        await self._run_all([("extractor", doc_id, payloads[doc_id]) for doc_id in doc_ids])
        results = []
        with Session(self.ctx.engine) as session:
            for doc_id in doc_ids:
                document_id = uuid.UUID(doc_id)
                state = session.get(RunDocument, (self.ctx.run_id, document_id))
                rows = session.scalar(
                    select(func.count())
                    .select_from(ItemLine)
                    .where(
                        ItemLine.run_id == self.ctx.run_id,
                        ItemLine.source_document_id == document_id,
                    )
                )
                results.append(
                    {
                        "doc_id": doc_id,
                        "status": state.status if state else "読込中",
                        "rows_saved": rows or 0,
                    }
                )
        return {"results": results}

    # ------------------------------------------------------------- TOOL-14

    def _next_round(self) -> int:
        with Session(self.ctx.engine) as session, session.begin():
            run = session.get(Run, self.ctx.run_id, with_for_update=True)
            if run is None or not refine_allowed(run.refine_rounds, self.control.limits):
                raise ToolError("REFINE_LIMIT", "自己修正は 2 巡までです")
            round_no = run.refine_rounds + 1
            run.refine_rounds = round_no
            return round_no

    def _open_items(self) -> dict[str, list[dict[str, Any]]]:
        """未解消の項目を、最初の引用元の書類ごとにまとめる。食い違いの項目は除く（GR-05）。"""
        groups: dict[str, list[dict[str, Any]]] = {}
        with Session(self.ctx.engine) as session:
            lines = load_lines(session, self.ctx.run_id)
        for line in lines:
            for name, field in line.fields.items():
                if not is_open_field(field) or field.candidates or not field.sources:
                    continue
                groups.setdefault(field.sources[0].document_id, []).append(
                    {
                        "row_id": line.id,
                        "item": name,
                        "value": field.value,
                        "reason": field.reason,
                        "sources": [
                            {
                                "doc_id": s.document_id,
                                "location": s.location,
                                "text": s.text,
                                "page": s.page,
                            }
                            for s in field.sources
                        ],
                    }
                )
        return groups

    def _values(self, items: list[dict[str, Any]]) -> dict[tuple[str, str], str | None]:
        wanted = {(i["row_id"], i["item"]) for i in items}
        with Session(self.ctx.engine) as session:
            lines = load_lines(session, self.ctx.run_id)
        return {
            (line.id, name): field.value
            for line in lines
            for name, field in line.fields.items()
            if (line.id, name) in wanted
        }

    async def refine_once(self) -> dict[str, Any]:
        round_no = self._next_round()
        groups = self._open_items()
        items = [item for group in groups.values() for item in group]
        before = self._values(items)
        await self._run_all(
            [
                (
                    "rereader",
                    doc_id,
                    {"doc_id": doc_id, "items": group, "past_corrections": self.past_corrections()},
                )
                for doc_id, group in sorted(groups.items())
            ]
        )
        after = self._values(items)
        corrected = sum(after.get(key) != value for key, value in before.items())
        return {"round": round_no, "corrected": corrected, "unchanged": len(before) - corrected}

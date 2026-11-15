"""TOOL-10 結果を保存する（03-agent.md、R-05-9、GR-03, GR-05、R-07-3, R-07-5）。

書くのは、その実行の作業領域（T-09〜T-11）と書類の読込状態（T-08）だけ。
"""

import uuid
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.agent.tools.context import RunContext, ToolError, document_in_run
from app.db.models import FieldCitation, FieldConflict, ItemLine, LineField, RunDocument
from app.domain.validation import FIELDS

MAX_ROWS = 200  # R-05-9
MARK_STATUSES = {"読込済", "スキップ", "読込失敗"}


def _check_source(session: Session, ctx: RunContext, source: dict[str, Any]) -> None:
    document_in_run(session, ctx, str(source.get("doc_id", "")))
    if not str(source.get("location") or "").strip():
        raise ToolError("INVALID_ARGUMENT", "引用元の location が空です")
    page = source.get("page")
    if page is not None and (not isinstance(page, int) or page < 1):
        raise ToolError("INVALID_ARGUMENT", "引用元の page は 1 以上の整数か null です")


def _citation(field_id: uuid.UUID, source: dict[str, Any], order: int) -> FieldCitation:
    return FieldCitation(
        id=uuid.uuid4(),
        line_field_id=field_id,
        document_id=uuid.UUID(str(source["doc_id"])),
        location=str(source["location"]),
        page=source.get("page"),
        text_snippet=str(source.get("text") or ""),
        sort_order=order,
    )


def extract_rows(ctx: RunContext, doc_id: str, rows: list[dict[str, Any]]) -> dict[str, Any]:
    """書類 1 つから読んだ品目行を足す。200 行を超えるなら何も保存せず ROW_LIMIT。"""
    with Session(ctx.engine) as session, session.begin():
        document_in_run(session, ctx, doc_id)
        for row in rows:
            items = row.get("items") or {}
            unknown = set(items) - set(FIELDS)
            if unknown:
                raise ToolError(
                    "INVALID_ARGUMENT", f"知らない項目です: {', '.join(sorted(unknown))}"
                )
            for item in items.values():
                for source in item.get("sources") or []:
                    _check_source(session, ctx, source)
        existing = session.scalar(
            select(func.count()).select_from(ItemLine).where(ItemLine.run_id == ctx.run_id)
        )
        total = (existing or 0) + len(rows)
        if total > MAX_ROWS:
            raise ToolError("ROW_LIMIT", f"品目行が {MAX_ROWS} 行を超えます（{total} 行）")
        last = session.scalar(
            select(func.max(ItemLine.line_no)).where(ItemLine.run_id == ctx.run_id)
        )
        row_ids = []
        for offset, row in enumerate(rows, start=1):
            line = ItemLine(
                id=uuid.uuid4(),
                case_id=ctx.case_id,
                run_id=ctx.run_id,
                line_no=(last or 0) + offset,
                source_document_id=uuid.UUID(doc_id),
            )
            session.add(line)
            session.flush()
            items = row.get("items") or {}
            for name in FIELDS:
                item = items.get(name) or {}
                field = LineField(
                    id=uuid.uuid4(),
                    item_line_id=line.id,
                    field_name=name,
                    value=item.get("value"),
                    unreadable=bool(item.get("unreadable")),
                    inch_original=item.get("inch_original"),
                )
                session.add(field)
                session.flush()
                for order, source in enumerate(item.get("sources") or []):
                    session.add(_citation(field.id, source, order))
            row_ids.append(str(line.id))
        return {"saved": len(rows), "row_ids": row_ids, "total_rows": total}


def correct_item(
    ctx: RunContext,
    row_id: str,
    item: str,
    new_value: str,
    source: dict[str, Any] | None,
    reason: str,
) -> dict[str, Any]:
    """自己修正で 1 項目の値を変える（R-07-5）。

    引用元が無ければ SOURCE_REQUIRED、食い違いの項目は CONFLICT_ITEM（GR-05）。
    """
    if not source:
        raise ToolError("SOURCE_REQUIRED", "原本の該当箇所を引用元として付けてください")
    if item not in FIELDS:
        raise ToolError("INVALID_ARGUMENT", f"知らない項目です: {item}")
    with Session(ctx.engine) as session, session.begin():
        try:
            line_id = uuid.UUID(row_id)
        except ValueError:
            raise ToolError(
                "INVALID_ARGUMENT", f"この実行の品目行ではありません: {row_id}"
            ) from None
        line = session.get(ItemLine, line_id)
        if line is None or line.run_id != ctx.run_id:
            raise ToolError("INVALID_ARGUMENT", f"この実行の品目行ではありません: {row_id}")
        _check_source(session, ctx, source)
        field = session.scalar(
            select(LineField).where(LineField.item_line_id == line.id, LineField.field_name == item)
        )
        if field is None:
            raise ToolError("INVALID_ARGUMENT", f"項目がありません: {item}")
        has_conflict = session.scalar(
            select(func.count())
            .select_from(FieldConflict)
            .where(FieldConflict.line_field_id == field.id)
        )
        if has_conflict:
            raise ToolError("CONFLICT_ITEM", "書類どうしで食い違う項目の値は選べません")
        if field.auto_fixed_from is None:  # 最初の修正の前の値を残す（空欄からの修正は空文字）
            field.auto_fixed_from = field.value or ""
        field.auto_fix_reason = reason
        field.value = new_value
        field.unreadable = False
        field.updated_at = datetime.now(UTC)
        session.execute(
            update(FieldCitation)
            .where(FieldCitation.line_field_id == field.id)
            .values(sort_order=FieldCitation.sort_order + 1)
        )
        session.add(_citation(field.id, source, 0))
        return {"saved": 1, "row_ids": [row_id], "total_rows": _total(session, ctx)}


def _total(session: Session, ctx: RunContext) -> int:
    count = session.scalar(
        select(func.count()).select_from(ItemLine).where(ItemLine.run_id == ctx.run_id)
    )
    return count or 0


def mark_document(ctx: RunContext, doc_id: str, status: str) -> dict[str, Any]:
    if status not in MARK_STATUSES:
        raise ToolError(
            "INVALID_ARGUMENT", f"status は {', '.join(sorted(MARK_STATUSES))} のどれかです"
        )
    with Session(ctx.engine) as session, session.begin():
        document = document_in_run(session, ctx, doc_id)
        state = session.get(RunDocument, (ctx.run_id, document.id))
        if state is None:
            raise ToolError("DOC_NOT_IN_RUN", doc_id)
        state.status = status
        state.skip_reason = "対応しない形式の添付" if status == "スキップ" else None
        state.updated_at = datetime.now(UTC)
        return {"saved": 1, "row_ids": [], "total_rows": _total(session, ctx)}

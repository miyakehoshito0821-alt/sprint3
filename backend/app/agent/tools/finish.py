"""TOOL-12 完了を判定して終える（03-agent.md 完了条件・出力形式、GR-03、T-03・T-07 の遷移）。

完了条件 (i)〜(v) をプログラムで数え、満たすときだけ作業領域を案件の結果にする。
(iii)「すべての項目に判定が付いている」は、保存されている判定が、いま TOOL-09 をかけたときの
判定と同じ（最新の値に検証がかかっている）ことで確かめる。判定の列は既定値が ok のため。
"""

from datetime import UTC, datetime
from typing import Any

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app.agent.tools.context import RunContext, ToolError
from app.agent.tools.standards import load_standards
from app.agent.tools.workspace import load_lines
from app.db.models import Case, Document, ItemLine, LineField, Run, RunDocument
from app.domain.validation import FIELDS, LineState, open_count, validate

DONE_STATUSES = {"読込済", "スキップ"}
MAX_REFINE_ROUNDS = 2  # R-07-1


def _judgements(lines: list[LineState]) -> dict[tuple[str, int, str], tuple[Any, ...]]:
    return {
        (line.id, line.line_no, name): (f.value, f.judgement, f.rule, f.reason)
        for line in lines
        for name, f in line.fields.items()
    }


def _unmet(session: Session, ctx: RunContext, run: Run) -> list[dict[str, str]]:
    unmet: list[dict[str, str]] = []
    states = session.execute(
        select(Document.file_name, RunDocument.status)
        .join(RunDocument, RunDocument.document_id == Document.id)
        .where(RunDocument.run_id == ctx.run_id)
        .order_by(Document.file_name)
    ).all()
    unread = [name for name, status in states if status not in DONE_STATUSES]
    if unread:
        unmet.append({"condition": "i", "detail": f"読込済でない書類: {', '.join(unread)}"})

    stored = load_lines(session, ctx.run_id, fill_missing=False)
    if not stored:
        return unmet  # 品目なし: (ii)〜(iv) は満たしたものとみなす
    lacking = [str(line.line_no) for line in stored if set(line.fields) != set(FIELDS)]
    if lacking:
        unmet.append(
            {"condition": "ii", "detail": f"11 項目がそろわない行: No {', '.join(lacking)}"}
        )

    expected = _judgements(validate(load_lines(session, ctx.run_id), load_standards(ctx.engine)))
    actual = _judgements(stored)
    if any(expected.get(key) != value for key, value in actual.items()) or len(
        {k[0] for k in expected}
    ) != len({k[0] for k in actual}):
        unmet.append(
            {"condition": "iii", "detail": "最新の値に仕様の検証（TOOL-09）がかかっていません"}
        )

    uncited = [
        str(line.line_no)
        for line in stored
        if not line.is_manually_added and not any(f.sources for f in line.fields.values())
    ]
    if uncited:
        unmet.append({"condition": "iv", "detail": f"引用元が無い行: No {', '.join(uncited)}"})

    remaining = open_count(stored)
    if remaining and run.refine_rounds < MAX_REFINE_ROUNDS:
        unmet.append(
            {
                "condition": "v",
                "detail": f"未解消 {remaining} 件、自己修正 {run.refine_rounds} 巡",
            }
        )
    return unmet


def finish_run(ctx: RunContext) -> dict[str, Any]:
    with Session(ctx.engine) as session, session.begin():
        run = session.get(Run, ctx.run_id, with_for_update=True)
        if run is None or run.status != "実行中":
            raise ToolError("INVALID_ARGUMENT", "実行中の実行ではありません")
        unmet = _unmet(session, ctx, run)
        if unmet:
            return {"ok": False, "unmet": unmet}

        lines = load_lines(session, ctx.run_id)
        fields = [f for line in lines for f in line.fields.values()]
        warn = sum(f.judgement == "warn" for f in fields)
        check = sum(f.judgement == "check" for f in fields)
        auto_fixed = session.scalar(
            select(func.count())
            .select_from(LineField)
            .join(ItemLine, ItemLine.id == LineField.item_line_id)
            .where(ItemLine.run_id == ctx.run_id, LineField.auto_fixed_from.is_not(None))
        )
        skipped = list(
            session.scalars(
                select(Document.file_name)
                .join(RunDocument, RunDocument.document_id == Document.id)
                .where(RunDocument.run_id == ctx.run_id, RunDocument.status == "スキップ")
                .order_by(Document.file_name)
            )
        )
        now = datetime.now(UTC)
        outcome = "成功" if lines else "品目なし"
        run.status, run.phase, run.finished_at = outcome, "完了", now
        run.line_count, run.warn_count, run.check_count = len(lines), warn, check
        run.auto_fixed_count = auto_fixed or 0

        case = session.get(Case, ctx.case_id, with_for_update=True)
        if case is None:
            raise ToolError("INVALID_ARGUMENT", "案件がありません")
        session.execute(  # 前に採用していた実行の結果を消す（T-03 の遷移）
            delete(ItemLine).where(ItemLine.case_id == case.id, ItemLine.run_id != ctx.run_id)
        )
        case.status, case.current_run_id, case.needs_rerun = "確認中", ctx.run_id, False
        case.version += 1
        case.updated_at = now
        return {
            "ok": True,
            "outcome": outcome,
            "summary": {
                "rows": len(lines),
                "warn": warn,
                "check": check,
                "auto_fixed": auto_fixed or 0,
                "refine_rounds": run.refine_rounds,
                "skipped_attachments": skipped,
            },
        }

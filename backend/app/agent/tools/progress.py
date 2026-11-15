"""TOOL-11 進捗を報告する（03-agent.md、S-03.E-13・E-14）。実行の段階と件数だけを書く。

自己修正の巡回数（T-07.refine_rounds）はハーネスが数える（GR-10）ので、refine_round は書かない。
「完了」の段階は TOOL-12 が書く。
"""

from typing import Any

from sqlalchemy.orm import Session

from app.agent.tools.context import RunContext, ToolError
from app.db.models import Run

PHASES = {"読み込み", "抽出", "検証", "自己修正"}


def report_progress(
    ctx: RunContext,
    phase: str,
    docs_done: int,
    docs_total: int,
    rows: int,
    warn: int,
    check: int,
    refine_round: int,
) -> dict[str, Any]:
    if phase not in PHASES:
        raise ToolError("INVALID_ARGUMENT", f"phase は {', '.join(sorted(PHASES))} のどれかです")
    if min(docs_done, docs_total, rows, warn, check, refine_round) < 0 or rows > 200:
        raise ToolError("INVALID_ARGUMENT", "件数は 0 以上（行は 200 まで）です")
    with Session(ctx.engine) as session, session.begin():
        run = session.get(Run, ctx.run_id)
        if run is None:
            raise ToolError("INVALID_ARGUMENT", "実行がありません")
        run.phase = phase
        run.docs_done, run.docs_total = docs_done, docs_total
        run.line_count, run.warn_count, run.check_count = rows, warn, check
    return {"ok": True}

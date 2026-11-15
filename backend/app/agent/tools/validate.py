"""TOOL-09 仕様を検証する（03-agent.md）。

作業領域の品目行に app/domain/validation.py の規則をかける。
"""

from typing import Any

from sqlalchemy.orm import Session

from app.agent.tools.context import RunContext, ToolError
from app.agent.tools.standards import load_standards
from app.agent.tools.workspace import load_lines, save_judged
from app.domain.validation import open_count, validate


def validate_workspace(ctx: RunContext, row_ids: list[str] | None = None) -> dict[str, Any]:
    """まとめと判定は全行にかける（まとめは行をまたぐため）。row_ids は返す結果を絞るだけ。"""
    table = load_standards(ctx.engine)
    with Session(ctx.engine) as session, session.begin():
        judged = validate(load_lines(session, ctx.run_id), table)
        save_judged(session, ctx.run_id, judged)
    known = {line.id for line in judged}
    if row_ids is not None and not set(row_ids) <= known:
        raise ToolError("INVALID_ARGUMENT", "この実行の品目行ではない row_id があります")
    wanted = set(row_ids) if row_ids is not None else known
    results = [
        {
            "row_id": line.id,
            "item": name,
            "judge": field.judgement,
            "rule": field.rule,
            "reason": field.reason or "",
        }
        for line in judged
        if line.id in wanted
        for name, field in line.fields.items()
    ]
    return {"results": results, "open_count": open_count(judged)}

"""TOOL-06 規格表を引く（03-agent.md）。同梱の 4 規格の表（T-05, T-06, T-16）を読むだけ。"""

from typing import Any

from sqlalchemy import Engine, select
from sqlalchemy.orm import Session

from app.db.models import Standard, StandardDimension, StandardGrade
from app.domain.validation import StandardsTable, lookup_standard


def load_standards(engine: Engine) -> StandardsTable:
    with Session(engine) as session:
        rows = session.execute(select(Standard.id, Standard.code)).all()
        codes = {standard_id: code for standard_id, code in rows}
        dimensions = session.execute(
            select(StandardDimension.standard_id, StandardDimension.od_mm, StandardDimension.wt_mm)
        ).all()
        grades = session.execute(select(StandardGrade.standard_id, StandardGrade.grade)).all()
    return StandardsTable(
        codes=frozenset(codes.values()),
        dimensions=frozenset((codes[s], od, wt) for s, od, wt in dimensions),
        grades=frozenset((codes[s], grade) for s, grade in grades),
    )


def look_up_standard(
    engine: Engine, standard: str, od_mm: str | None, wt_mm: str | None, grade: str | None
) -> dict[str, Any]:
    return lookup_standard(load_standards(engine), standard, od_mm, wt_mm, grade)

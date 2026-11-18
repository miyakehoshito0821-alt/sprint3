"""修正の例（F-17、R-17-3、03-agent.md Part 2「伏せ字と修正の例」、ADR-011）。

実行の始めに T-17 から、すべての案件の例を新しい順に読み、同じ「項目名・元の値・直した値」は
新しい 1 件にまとめて、30 件までにする。元の案件の ID は伏せ字のためだけに持ち、LLM には渡さない。
"""

import uuid
from dataclasses import dataclass
from typing import Any

from sqlalchemy import Engine, select
from sqlalchemy.orm import Session

from app.db.models import CorrectionExample

MAX_EXAMPLES = 30


@dataclass(frozen=True)
class Example:
    case_id: uuid.UUID
    item: str
    before: str | None
    after: str | None
    reason: str | None
    standard: str | None
    document_kind: str | None

    def payload(self) -> dict[str, Any]:
        """サブエージェントへの入力の形（元の案件の ID は含めない）。"""
        return {
            "item": self.item,
            "before": self.before,
            "after": self.after,
            "reason": self.reason,
            "standard": self.standard,
            "document_kind": self.document_kind,
        }


def load_examples(engine: Engine) -> list[Example]:
    examples: list[Example] = []
    seen: set[tuple[str, str | None, str | None]] = set()
    with Session(engine) as session:
        rows = session.scalars(
            select(CorrectionExample).order_by(
                CorrectionExample.created_at.desc(), CorrectionExample.id
            )
        )
        for row in rows:
            key = (row.field_name, row.before_value, row.after_value)
            if key in seen:
                continue
            seen.add(key)
            examples.append(
                Example(
                    case_id=row.case_id,
                    item=row.field_name,
                    before=row.before_value,
                    after=row.after_value,
                    reason=row.reason,
                    standard=row.standard,
                    document_kind=row.document_kind,
                )
            )
            if len(examples) == MAX_EXAMPLES:
                break
    return examples

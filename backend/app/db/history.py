"""T-14 case_histories への追記（N-10）。追記だけで更新しない。"""

import uuid
from typing import Any

from sqlalchemy.orm import Session

from app.db.models import CaseHistory


def record_case_history(
    db: Session,
    *,
    case_id: uuid.UUID,
    user_id: uuid.UUID,
    action_type: str,
    before: dict[str, Any] | None = None,
    after: dict[str, Any] | None = None,
) -> None:
    db.add(
        CaseHistory(
            id=uuid.uuid4(),
            case_id=case_id,
            user_id=user_id,
            action_type=action_type,
            before_data=before,
            after_data=after,
        )
    )

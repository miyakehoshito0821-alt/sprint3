"""T-18 case_customers 案件の顧客名と、失敗の理由 MASKING_FAILED。

F-18、ADR-011、06-data-model.md T-07・T-18。

表の追加と、T-07.failure_code の許す値に MASKING_FAILED を足すだけ。
戻すときは、MASKING_FAILED の実行があると元の制約に戻せないので、
止めて件数を出す（黙って書き換えない）。

Revision ID: 0006
"""

import sqlalchemy as sa
from alembic import op

revision = "0006"
down_revision = "0005"
branch_labels = None
depends_on = None

CODES = (
    "'LLM_API_ERROR', 'FILE_UNREADABLE', 'ROW_LIMIT', 'CANCELLED', 'TIMEOUT',"
    " 'TOOL_CALL_LIMIT', 'TOKEN_LIMIT', 'BUDGET_LIMIT', 'INTERRUPTED'"
)


def upgrade() -> None:
    op.execute(
        """
CREATE TABLE case_customers (
    id uuid PRIMARY KEY,
    case_id uuid NOT NULL REFERENCES cases (id) ON DELETE CASCADE,
    position integer NOT NULL CHECK (position BETWEEN 1 AND 5),
    name text NOT NULL CHECK (char_length(name) BETWEEN 1 AND 100),
    CONSTRAINT uq_case_customer_position UNIQUE (case_id, position)
);
"""
    )
    op.drop_constraint("runs_failure_code_check", "runs", type_="check")
    op.create_check_constraint(
        "runs_failure_code_check", "runs", f"failure_code IN ({CODES}, 'MASKING_FAILED')"
    )


def downgrade() -> None:
    connection = op.get_bind()
    masked = connection.execute(
        sa.text("SELECT count(*) FROM runs WHERE failure_code = 'MASKING_FAILED'")
    ).scalar_one()
    if masked:
        raise RuntimeError(f"失敗の理由が MASKING_FAILED の実行が {masked} 件あるため、戻せません")
    op.drop_constraint("runs_failure_code_check", "runs", type_="check")
    op.create_check_constraint("runs_failure_code_check", "runs", f"failure_code IN ({CODES})")
    op.execute("DROP TABLE case_customers")

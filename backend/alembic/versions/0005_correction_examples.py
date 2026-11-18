"""T-17 correction_examples 修正の例（F-17、ADR-011、06-data-model.md T-17）。表の追加だけ。

Revision ID: 0005
"""

from alembic import op

revision = "0005"
down_revision = "0004"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
CREATE TABLE correction_examples (
    id uuid PRIMARY KEY,
    case_id uuid NOT NULL REFERENCES cases (id) ON DELETE CASCADE,
    user_id uuid NOT NULL REFERENCES users (id) ON DELETE RESTRICT,
    field_name text NOT NULL CHECK (field_name IN (
        'desc', 'std', 'grade', 'od', 'wt', 'len', 'end', 'qty', 'unit', 'deliv', 'rem')),
    before_value text NULL,
    after_value text NULL,
    reason text NULL CHECK (char_length(reason) BETWEEN 1 AND 500),
    standard text NULL,
    document_kind text NULL CHECK (document_kind IN ('xlsx', 'pdf', 'eml')),
    created_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX ix_correction_examples_created_at ON correction_examples (created_at DESC);
"""
    )


def downgrade() -> None:
    op.execute("DROP TABLE correction_examples")

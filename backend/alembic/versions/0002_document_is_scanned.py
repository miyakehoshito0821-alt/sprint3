"""T-04.is_scanned（ADR-007）。列の追加だけ。既存の行は false。

Revision ID: 0002
"""

from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("ALTER TABLE documents ADD COLUMN is_scanned boolean NOT NULL DEFAULT false")


def downgrade() -> None:
    op.execute("ALTER TABLE documents DROP COLUMN is_scanned")

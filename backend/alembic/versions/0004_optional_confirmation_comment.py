"""確認済みのコメントを任意にする（ADR-012、06-data-model.md T-10・T-13・§7）。

T-10: 確認済みかどうかは confirmed_at で決める。
confirmed_by と confirmed_at は同時に NOT NULL / null、
コメントは確認済みのときだけ持て、1〜500 文字。
T-13: confirm のコメント必須をやめ、comment を 1〜500 文字にする。

戻すときは、コメントの無い確認済みの行があると元の制約に戻せないので、止めて件数を出す（黙って書き換えない）。

Revision ID: 0004
"""

import sqlalchemy as sa
from alembic import op

revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.drop_constraint("ck_line_fields_confirmed", "line_fields", type_="check")
    op.drop_constraint("line_fields_confirmed_comment_check", "line_fields", type_="check")
    op.create_check_constraint(
        "ck_line_fields_confirmed",
        "line_fields",
        "((confirmed_by IS NULL) = (confirmed_at IS NULL))"
        " AND (confirmed_comment IS NULL OR confirmed_at IS NOT NULL)",
    )
    op.create_check_constraint(
        "ck_line_fields_confirmed_comment_length",
        "line_fields",
        "char_length(confirmed_comment) BETWEEN 1 AND 500",
    )
    op.drop_constraint("ck_field_histories_comment", "field_histories", type_="check")
    op.create_check_constraint(
        "ck_field_histories_comment_length",
        "field_histories",
        "char_length(comment) BETWEEN 1 AND 500",
    )


def downgrade() -> None:
    connection = op.get_bind()
    fields = connection.execute(
        sa.text(
            "SELECT count(*) FROM line_fields"
            " WHERE confirmed_at IS NOT NULL AND confirmed_comment IS NULL"
        )
    ).scalar_one()
    histories = connection.execute(
        sa.text(
            "SELECT count(*) FROM field_histories WHERE action_type = 'confirm' AND comment IS NULL"
        )
    ).scalar_one()
    if fields or histories:
        raise RuntimeError(
            f"コメントの無い確認済みの項目が {fields} 件、コメントの無い確認済みの履歴が"
            f" {histories} 件あるため、戻せません。コメントを入れてから戻してください"
        )
    op.drop_constraint("ck_field_histories_comment_length", "field_histories", type_="check")
    op.create_check_constraint(
        "ck_field_histories_comment",
        "field_histories",
        "action_type <> 'confirm' OR comment IS NOT NULL",
    )
    op.drop_constraint("ck_line_fields_confirmed_comment_length", "line_fields", type_="check")
    op.drop_constraint("ck_line_fields_confirmed", "line_fields", type_="check")
    op.create_check_constraint(
        "line_fields_confirmed_comment_check", "line_fields", "char_length(confirmed_comment) >= 1"
    )
    op.create_check_constraint(
        "ck_line_fields_confirmed",
        "line_fields",
        "(confirmed_comment IS NULL AND confirmed_by IS NULL AND confirmed_at IS NULL)"
        " OR (confirmed_comment IS NOT NULL AND confirmed_by IS NOT NULL"
        " AND confirmed_at IS NOT NULL)",
    )

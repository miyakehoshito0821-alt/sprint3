"""確認済みのコメントを任意にする（ADR-012、06-data-model.md T-10・T-13・§7）。

TC-137 の T-10・T-13。
"""

import os
import uuid
from datetime import UTC, datetime

import pytest
from sqlalchemy import Connection, Engine, create_engine, text
from sqlalchemy.engine import make_url

from app.db.migrate import downgrade_to, upgrade_to_head
from tests.integration.test_db_constraints import (
    insert,
    new_case,
    new_field,
    new_line,
    new_run,
    rejects,
    user_id,
)

NOW = datetime(2026, 11, 18, tzinfo=UTC)


def field_in_new_case(connection: Connection, **overrides: object) -> uuid.UUID:
    case_id = new_case(connection)
    line_id = new_line(connection, case_id, new_run(connection, case_id))
    return new_field(connection, line_id, judgement="warn", rule="a", reason="空欄", **overrides)


def confirmed(connection: Connection, comment: str | None = None) -> dict[str, object]:
    return {"confirmed_by": user_id(connection), "confirmed_at": NOW, "confirmed_comment": comment}


def test_tc137_a_field_can_be_confirmed_without_a_comment(engine: Engine) -> None:
    with engine.begin() as connection:
        field_in_new_case(connection, **confirmed(connection))


def test_tc137_confirmed_by_and_confirmed_at_go_together(engine: Engine) -> None:
    rejects(engine, lambda c: field_in_new_case(c, confirmed_by=user_id(c)))
    rejects(engine, lambda c: field_in_new_case(c, confirmed_at=NOW))


def test_tc137_a_comment_needs_a_confirmation_and_at_most_500_characters(engine: Engine) -> None:
    rejects(engine, lambda c: field_in_new_case(c, confirmed_comment="確認"))
    rejects(engine, lambda c: field_in_new_case(c, **confirmed(c, "x" * 501)))
    rejects(engine, lambda c: field_in_new_case(c, **confirmed(c, "")))
    with engine.begin() as connection:
        field_in_new_case(connection, **confirmed(connection, "x" * 500))


def history(connection: Connection, field_id: uuid.UUID, **values: object) -> None:
    insert(
        connection,
        "field_histories",
        {"id": uuid.uuid4(), "line_field_id": field_id, "user_id": user_id(connection), **values},
    )


def test_tc137_a_confirm_history_may_have_no_comment_and_comments_are_at_most_500(
    engine: Engine,
) -> None:
    with engine.begin() as connection:
        history(connection, field_in_new_case(connection), action_type="confirm", comment=None)
    rejects(
        engine,
        lambda c: history(c, field_in_new_case(c), action_type="edit", comment="x" * 501),
    )


@pytest.fixture
def scratch_url() -> str:
    base = make_url(os.environ["DATABASE_URL"])
    admin = create_engine(base, isolation_level="AUTOCOMMIT")
    with admin.connect() as connection:
        connection.execute(text("DROP DATABASE IF EXISTS test_salt_pipe_adr012 WITH (FORCE)"))
        connection.execute(text("CREATE DATABASE test_salt_pipe_adr012"))
    admin.dispose()
    url: str = base.set(database="test_salt_pipe_adr012").render_as_string(hide_password=False)
    return url


def test_downgrade_stops_when_a_confirmation_has_no_comment(scratch_url: str) -> None:
    upgrade_to_head(scratch_url)
    scratch = create_engine(scratch_url)
    with scratch.begin() as connection:
        field_in_new_case(connection, **confirmed(connection))

    with pytest.raises(RuntimeError, match="コメントの無い確認済みの項目が 1 件"):
        downgrade_to(scratch_url, "0003")

    with scratch.begin() as connection:  # 黙って書き換えていない
        assert (
            connection.execute(
                text(
                    "SELECT count(*) FROM line_fields WHERE confirmed_comment IS NULL"
                    " AND confirmed_at IS NOT NULL"
                )
            ).scalar_one()
            == 1
        )
        connection.execute(text("UPDATE line_fields SET confirmed_comment = '確認'"))
    downgrade_to(scratch_url, "0003")  # コメントを入れれば戻せる
    upgrade_to_head(scratch_url)
    scratch.dispose()

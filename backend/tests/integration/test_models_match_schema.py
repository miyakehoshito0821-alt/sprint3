"""app/db/models.py の写像が、マイグレーション後の実体（06-data-model.md §3）と一致すること。"""

import os

from sqlalchemy import Engine, create_engine, inspect, text
from sqlalchemy.engine import make_url

from app.db.migrate import downgrade_one, upgrade_to_head
from app.db.models import Base


def test_every_table_and_column_in_the_models_exists_with_the_same_nullability(
    engine: Engine,
) -> None:
    inspector = inspect(engine)
    tables = [t for t in inspector.get_table_names() if t != "alembic_version"]
    assert sorted(Base.metadata.tables) == sorted(tables)
    for name, model_table in Base.metadata.tables.items():
        actual = {c["name"]: c["nullable"] for c in inspector.get_columns(name)}
        expected = {c.name: c.nullable for c in model_table.columns}
        assert actual == expected, name


def test_migration_can_be_rolled_back_and_applied_again() -> None:
    base = make_url(os.environ["DATABASE_URL"])
    admin = create_engine(base, isolation_level="AUTOCOMMIT")
    with admin.connect() as connection:
        connection.execute(text("DROP DATABASE IF EXISTS test_salt_pipe_migrate WITH (FORCE)"))
        connection.execute(text("CREATE DATABASE test_salt_pipe_migrate"))
    url = base.set(database="test_salt_pipe_migrate").render_as_string(hide_password=False)

    upgrade_to_head(url)
    downgrade_one(url)  # 0004 確認済みのコメントを任意に（ADR-012）
    downgrade_one(url)  # 0003 規格表の中身（tests/integration/test_standards_seed.py）
    downgrade_one(url)  # 0002 documents.is_scanned
    scratch = create_engine(url)
    tables = inspect(scratch).get_table_names()
    assert "documents" in tables
    assert "is_scanned" not in {c["name"] for c in inspect(scratch).get_columns("documents")}
    scratch.dispose()
    upgrade_to_head(url)

    with admin.connect() as connection:
        connection.execute(text("DROP DATABASE test_salt_pipe_migrate WITH (FORCE)"))
    admin.dispose()

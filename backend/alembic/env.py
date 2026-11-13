"""Alembic の実行環境。

接続は app/db/migrate.py から config.attributes で受け取るか、DATABASE_URL から作る。
"""

import os

from alembic import context
from sqlalchemy import create_engine

config = context.config


def run_migrations_online() -> None:
    connection = config.attributes.get("connection")
    if connection is not None:
        context.configure(connection=connection)
        with context.begin_transaction():
            context.run_migrations()
        return
    engine = create_engine(config.get_main_option("sqlalchemy.url") or os.environ["DATABASE_URL"])
    with engine.begin() as own_connection:
        context.configure(connection=own_connection)
        with context.begin_transaction():
            context.run_migrations()
    engine.dispose()


run_migrations_online()

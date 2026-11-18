"""起動時のマイグレーション（08-infrastructure.md §5 手順 4）。"""

from pathlib import Path

from alembic import command
from alembic.config import Config

ALEMBIC_INI = Path(__file__).resolve().parents[2] / "alembic.ini"


def alembic_config(database_url: str) -> Config:
    config = Config(str(ALEMBIC_INI))
    config.set_main_option("sqlalchemy.url", database_url.replace("%", "%%"))
    return config


def upgrade_to_head(database_url: str) -> None:
    command.upgrade(alembic_config(database_url), "head")


def downgrade_one(database_url: str) -> None:
    command.downgrade(alembic_config(database_url), "-1")


def downgrade_to(database_url: str, revision: str) -> None:
    """指定のリビジョンまで戻す（テストと手作業の戻し用）。"""
    command.downgrade(alembic_config(database_url), revision)

"""backend の入口（08-infrastructure.md §5 起動の手順）。

1. 設定の確認（足りなければ起動しない）
4. マイグレーションを最新まで当てる（初期データを含む）
（JOB-02 は Task 19 で足す）
"""

import os
from collections.abc import Mapping
from pathlib import Path

from fastapi import FastAPI
from sqlalchemy import Engine, create_engine

from app.api import auth, case_detail, cases, documents
from app.api.errors import install_error_handlers
from app.api.middleware import make_guard
from app.config import ENV_EXAMPLE_PATH, MissingSettingsError, load_settings
from app.db.migrate import upgrade_to_head
from app.logging import log


def create_app(
    example_path: Path = ENV_EXAMPLE_PATH,
    env: Mapping[str, str] | None = None,
    engine: Engine | None = None,
) -> FastAPI:
    try:
        settings = load_settings(example_path, env)
    except MissingSettingsError as error:
        log("error", "必要な設定が足りないため起動しません", missing=error.missing)
        raise
    app = FastAPI(title="引合書整理エージェント")
    app.state.settings = settings
    app.state.engine = engine or create_engine(settings["DATABASE_URL"], pool_pre_ping=True)
    install_error_handlers(app)
    app.middleware("http")(make_guard(settings["APP_ORIGIN"]))
    app.include_router(auth.router)
    app.include_router(cases.router)
    app.include_router(documents.router)
    app.include_router(case_detail.router)
    return app


def app_factory() -> FastAPI:
    """uvicorn --factory から呼ぶ。"""
    app = create_app()
    upgrade_to_head(os.environ["DATABASE_URL"])
    log("info", "マイグレーションを最新まで当てました")
    return app

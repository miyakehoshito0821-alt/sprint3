"""backend の入口（08-infrastructure.md §5 起動の手順）。

1. 設定の確認（足りなければ起動しない）
4. マイグレーションを最新まで当てる（初期データを含む）
5. JOB-02 中断した実行の回復（lifespan の起動時）。停止のときは動いている JOB-01 を止めて待つ
"""

import os
from collections.abc import AsyncIterator, Mapping
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from sqlalchemy import Engine, create_engine

from app.agent.guardrails import RunLimits
from app.agent.job import AgentFn, JobRegistry
from app.agent.orchestrator import make_ag01
from app.agent.recovery import recover_interrupted_runs
from app.api import auth, case_detail, cases, confirm, documents, items, runs, stats
from app.api.errors import install_error_handlers
from app.api.middleware import make_guard
from app.config import ENV_EXAMPLE_PATH, MissingSettingsError, load_settings
from app.db.migrate import upgrade_to_head
from app.logging import log


def create_app(
    example_path: Path = ENV_EXAMPLE_PATH,
    env: Mapping[str, str] | None = None,
    engine: Engine | None = None,
    agent: AgentFn | None = None,
    run_limits: RunLimits | None = None,
) -> FastAPI:
    try:
        settings = load_settings(example_path, env)
    except MissingSettingsError as error:
        log("error", "必要な設定が足りないため起動しません", missing=error.missing)
        raise

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        # 確かめた文書: https://fastapi.tiangolo.com/advanced/events/
        recover_interrupted_runs(app.state.engine)
        yield
        app.state.jobs.stop_all()

    app = FastAPI(title="引合書整理エージェント", lifespan=lifespan)
    app.state.settings = settings
    app.state.engine = engine or create_engine(settings["DATABASE_URL"], pool_pre_ping=True)
    app.state.jobs = JobRegistry()
    app.state.agent = agent or make_ag01(settings["CLAUDE_MODEL"])
    app.state.run_limits = run_limits or RunLimits()
    install_error_handlers(app)
    app.middleware("http")(make_guard(settings["APP_ORIGIN"]))
    app.include_router(auth.router)
    app.include_router(cases.router)
    app.include_router(documents.router)
    app.include_router(case_detail.router)
    app.include_router(runs.router)
    app.include_router(items.router)
    app.include_router(confirm.router)
    app.include_router(stats.router)
    return app


def app_factory() -> FastAPI:
    """uvicorn --factory から呼ぶ。"""
    app = create_app()
    upgrade_to_head(os.environ["DATABASE_URL"])
    log("info", "マイグレーションを最新まで当てました")
    return app

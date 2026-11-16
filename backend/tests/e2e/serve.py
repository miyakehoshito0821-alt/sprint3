"""E2E 用の backend の入口（docker-compose.e2e.yml、ADR-010）。

本番の入口（app.main.app_factory）と同じく組み立ててマイグレーションを当てる。
違いは、AG-01 の LLM だけを評価・スタブと同じスクリプト（サンプルの書類を読んで保存する）に
差し替えること。本番の入口には使わない。
"""

import os

from fastapi import FastAPI

from app.db.migrate import upgrade_to_head
from app.logging import log
from app.main import create_app
from tests.helpers.stub_scripts import E2E, ag01


def app_factory() -> FastAPI:
    """uvicorn --factory から呼ぶ。"""
    app = create_app(agent=ag01(E2E))
    upgrade_to_head(os.environ["DATABASE_URL"])
    log("info", "E2E 用: LLM をスタブにした backend を起動しました")
    return app

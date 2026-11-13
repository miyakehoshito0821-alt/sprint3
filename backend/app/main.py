"""backend の入口（08-infrastructure.md §5 起動の手順）。

1. 設定の確認（足りなければ起動しない）
4. マイグレーションを最新まで当てる（初期データを含む）
（JOB-02 は Task 19 で足す）
"""

import json
import os
import sys
from collections.abc import Mapping
from pathlib import Path

from fastapi import FastAPI

from app.config import ENV_EXAMPLE_PATH, MissingSettingsError, load_settings
from app.db.migrate import upgrade_to_head


def log(level: str, message: str, **fields: object) -> None:
    """1 行 1 件の JSON を標準出力へ（08 §7）。"""
    print(json.dumps({"level": level, "message": message, **fields}, ensure_ascii=False))
    sys.stdout.flush()


def create_app(
    example_path: Path = ENV_EXAMPLE_PATH,
    env: Mapping[str, str] | None = None,
) -> FastAPI:
    try:
        load_settings(example_path, env)
    except MissingSettingsError as error:
        log("error", "必要な設定が足りないため起動しません", missing=error.missing)
        raise
    return FastAPI(title="引合書整理エージェント")


def app_factory() -> FastAPI:
    """uvicorn --factory から呼ぶ。"""
    app = create_app()
    upgrade_to_head(os.environ["DATABASE_URL"])
    log("info", "マイグレーションを最新まで当てました")
    return app

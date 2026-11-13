"""backend の入口（08-infrastructure.md §5 起動の手順）。

1. 設定の確認（足りなければ起動しない）
（マイグレーションは Task 3、JOB-02 は Task 19 で足す）
"""

import json
import sys
from collections.abc import Mapping
from pathlib import Path

from fastapi import FastAPI

from app.config import ENV_EXAMPLE_PATH, MissingSettingsError, load_settings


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
    return create_app()

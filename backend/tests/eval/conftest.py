"""評価・スタブの準備。結合テストと同じテスト用データベースを使う（09-verification.md 冒頭）。"""

import os
from collections.abc import Callable, Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine

from app.agent.guardrails import RunLimits
from app.agent.job import AgentFn
from app.main import create_app
from tests.conftest import APP_ORIGIN, login


@pytest.fixture(autouse=True)
def _clean_after_each_test(clean_business_data: None) -> Iterator[None]:
    yield


@pytest.fixture
def make_client(
    engine: Engine, tmp_path: Path
) -> Iterator[Callable[[AgentFn, RunLimits | None], TestClient]]:
    clients: list[TestClient] = []

    def make(agent: AgentFn, limits: RunLimits | None = None) -> TestClient:
        env = {
            **os.environ,
            "APP_ORIGIN": APP_ORIGIN,
            "DOCUMENT_STORAGE_DIR": str(tmp_path / "documents"),
            "TRACE_DIR": str(tmp_path / "traces"),
        }
        app = create_app(env=env, engine=engine, agent=agent, run_limits=limits)
        test_client = TestClient(app, base_url=APP_ORIGIN, headers={"Origin": APP_ORIGIN})
        test_client.__enter__()
        clients.append(test_client)
        login(test_client)
        return test_client

    yield make
    for test_client in clients:
        test_client.__exit__(None, None, None)

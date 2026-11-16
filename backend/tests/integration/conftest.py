"""結合テストの準備。共通のフィクスチャは tests/conftest.py にある。"""

from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine

from tests.conftest import APP_ORIGIN, login, seed_user
from tests.helpers.review import make_reviewed

__all__ = ["APP_ORIGIN", "login", "seed_user"]


@pytest.fixture(autouse=True)
def _clean_after_each_test(clean_business_data: None) -> Iterator[None]:
    yield


@pytest.fixture
def reviewed(client: TestClient, engine: Engine, tmp_path: Path) -> dict[str, Any]:
    """確認中の案件（tests/helpers/review.py）。"""
    return make_reviewed(client, engine, tmp_path)

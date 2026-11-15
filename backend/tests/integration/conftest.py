"""結合テストの準備。共通のフィクスチャは tests/conftest.py にある。"""

from collections.abc import Iterator

import pytest

from tests.conftest import APP_ORIGIN, login, seed_user

__all__ = ["APP_ORIGIN", "login", "seed_user"]


@pytest.fixture(autouse=True)
def _clean_after_each_test(clean_business_data: None) -> Iterator[None]:
    yield

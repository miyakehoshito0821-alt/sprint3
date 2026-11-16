"""案件の状態遷移（06-data-model.md T-03）。TC-135。"""

import itertools

import pytest

from app.domain.case_state import STATUSES, TRANSITIONS, InvalidTransition, check_transition

ALLOWED = {
    ("未実行", "実行中"),
    ("失敗", "実行中"),
    ("確認中", "実行中"),
    ("実行中", "確認中"),
    ("実行中", "失敗"),
    ("確認中", "確定済み"),
    ("確定済み", "確認中"),
}


def test_tc135_the_table_has_exactly_the_transitions_of_t03() -> None:
    assert set(TRANSITIONS) == ALLOWED
    assert set(STATUSES) == {"未実行", "実行中", "確認中", "失敗", "確定済み"}


@pytest.mark.parametrize("pair", sorted(ALLOWED))
def test_tc135_transitions_in_the_table_are_allowed(pair: tuple[str, str]) -> None:
    check_transition(*pair)


@pytest.mark.parametrize("pair", sorted(set(itertools.product(STATUSES, STATUSES)) - ALLOWED))
def test_tc135_transitions_not_in_the_table_are_rejected(pair: tuple[str, str]) -> None:
    with pytest.raises(InvalidTransition):
        check_transition(*pair)

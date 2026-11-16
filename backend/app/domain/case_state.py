"""案件の状態遷移（06-data-model.md T-03 の表）。表に無い遷移は拒む（TC-135）。"""

STATUSES = ("未実行", "実行中", "確認中", "失敗", "確定済み")

TRANSITIONS: dict[tuple[str, str], str] = {
    ("未実行", "実行中"): "実行の開始",
    ("失敗", "実行中"): "実行の開始（再実行）",
    ("確認中", "実行中"): "実行の開始（再実行、確認の了承後）",
    ("実行中", "確認中"): "TOOL-12 ok（成功・品目なし）",
    ("実行中", "失敗"): "失敗・中止・上限到達",
    ("確認中", "確定済み"): "確定",
    ("確定済み", "確認中"): "確定解除",
}


class InvalidTransition(Exception):
    def __init__(self, current: str, target: str) -> None:
        super().__init__(f"{current} → {target} は案件の状態遷移の表にありません")
        self.current = current
        self.target = target


def check_transition(current: str, target: str) -> None:
    if (current, target) not in TRANSITIONS:
        raise InvalidTransition(current, target)

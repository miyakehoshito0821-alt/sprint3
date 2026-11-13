"""設定の読み込み（08-infrastructure.md §4・§5）。

.env.example に並んだ変数がすべて環境にあることを確かめ、足りなければ起動しない。
"""

import os
from collections.abc import Mapping
from pathlib import Path

# リポジトリの根（コンテナでも同じ並び: <根>/backend/app/config.py）
APP_ROOT = Path(__file__).resolve().parents[2]
ENV_EXAMPLE_PATH = APP_ROOT / ".env.example"


class MissingSettingsError(RuntimeError):
    def __init__(self, missing: list[str]) -> None:
        self.missing = missing
        super().__init__(f"必要な設定がありません: {', '.join(missing)}")


def required_names(example_path: Path) -> list[str]:
    names: list[str] = []
    for line in example_path.read_text(encoding="utf-8").splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#") or "=" not in stripped:
            continue
        names.append(stripped.split("=", 1)[0].strip())
    return names


def load_settings(
    example_path: Path = ENV_EXAMPLE_PATH,
    env: Mapping[str, str] | None = None,
) -> dict[str, str]:
    source = os.environ if env is None else env
    names = required_names(example_path)
    missing = [name for name in names if not source.get(name)]
    if missing:
        raise MissingSettingsError(missing)
    return {name: source[name] for name in names}


def resolve_from_root(path: str) -> Path:
    """相対パスはアプリの根から解決する（TRACE_DIR = backend/traces）。"""
    candidate = Path(path)
    return candidate if candidate.is_absolute() else APP_ROOT / candidate

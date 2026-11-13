"""実行ごとのトレース `backend/traces/{run_id}.jsonl`（03-agent.md 実行の記録、N-09）。

1 行 1 件の JSON。ツールの名前・引数・戻り値、思考の要約、ツール呼び出しのあいだのテキストを残す。
"""

import json
import secrets
import string
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

_RUN_ID_ALPHABET = string.ascii_lowercase + string.digits


def new_run_id(now: datetime | None = None) -> str:
    """T-07.id: `run_YYYYMMDD_HHMMSS_xxxx`（日時は UTC、xxxx は小文字英数字 4 文字のランダム）。"""
    moment = (now or datetime.now(UTC)).astimezone(UTC)
    suffix = "".join(secrets.choice(_RUN_ID_ALPHABET) for _ in range(4))
    return f"run_{moment:%Y%m%d_%H%M%S}_{suffix}"


class TraceWriter:
    def __init__(self, path: Path) -> None:
        self.path = path
        path.parent.mkdir(parents=True, exist_ok=True)

    def write(self, kind: str, **fields: Any) -> None:
        record = {"ts": datetime.now(UTC).isoformat(), "kind": kind, **fields}
        with self.path.open("a", encoding="utf-8") as stream:
            stream.write(json.dumps(record, ensure_ascii=False, default=str) + "\n")

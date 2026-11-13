"""1 行 1 件の JSON を標準出力へ（08-infrastructure.md §7）。書類の中身は書かない。"""

import json
import sys


def log(level: str, message: str, **fields: object) -> None:
    print(json.dumps({"level": level, "message": message, **fields}, ensure_ascii=False))
    sys.stdout.flush()

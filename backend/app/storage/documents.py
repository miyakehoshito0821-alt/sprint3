"""原本の置き場所（08-infrastructure.md §1 document_storage、06 T-04.storage_path）。

原本は書き換えない（GR-03）。消すのは書類を外す・案件の削除のときだけ。
"""

import uuid
from pathlib import Path


def document_path(root: Path, case_id: uuid.UUID, document_id: uuid.UUID, extension: str) -> Path:
    return root / str(case_id) / f"{document_id}{extension}"


def save_document(path: Path, content: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("xb") as stream:  # 既にあるファイルは書き換えない
        stream.write(content)
    path.chmod(0o440)


def delete_document(path: Path) -> None:
    path.unlink(missing_ok=True)

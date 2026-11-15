"""ツールが共通に受け取る実行の文脈と、ツールのエラー（03-agent.md ツール一覧、GR-02）。

対象の案件と実行はハーネスが RunContext に入れて渡し、ツールの引数には出さない。
"""

import uuid
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

from sqlalchemy import Engine, select
from sqlalchemy.orm import Session

from app.db.models import Document, RunDocument


@dataclass(frozen=True)
class RunContext:
    engine: Engine
    run_id: str
    case_id: uuid.UUID
    document_root: Path  # 原本の置き場所の根（DOCUMENT_STORAGE_DIR）


class ToolError(Exception):
    """エージェントに返すエラー。code は 03-agent.md のツール一覧のもの。"""

    def __init__(self, code: str, message: str = "", document_id: str | None = None) -> None:
        super().__init__(f"{code}: {message}" if message else code)
        self.code = code
        self.message = message
        self.document_id = document_id  # FILE_UNREADABLE のとき、開けなかった書類


def document_in_run(session: Session, ctx: RunContext, doc_id: str) -> Document:
    """その実行の書類一覧（T-08）にある書類だけを返す。それ以外は DOC_NOT_IN_RUN（GR-02）。"""
    try:
        document_id = uuid.UUID(doc_id)
    except ValueError:
        raise ToolError("DOC_NOT_IN_RUN", doc_id) from None
    document = session.scalar(
        select(Document)
        .join(RunDocument, RunDocument.document_id == Document.id)
        .where(RunDocument.run_id == ctx.run_id, Document.id == document_id)
    )
    if document is None or document.case_id != ctx.case_id:
        raise ToolError("DOC_NOT_IN_RUN", doc_id)
    return document


def read_original(document: Document) -> bytes:
    """原本を読み取り専用で開く（GR-03）。開けなければ FILE_UNREADABLE。"""
    try:
        with Path(document.storage_path).open("rb") as stream:
            return stream.read()
    except OSError:
        raise unreadable(document) from None


def load_document(ctx: RunContext, doc_id: str, kind: str) -> tuple[Document, bytes]:
    with Session(ctx.engine) as session:
        document = document_in_run(session, ctx, doc_id)
        session.expunge(document)
    if document.kind != kind:
        raise ToolError("INVALID_ARGUMENT", f"{document.file_name} は {kind} ではありません")
    return document, read_original(document)


def unreadable(document: Document) -> ToolError:
    return ToolError("FILE_UNREADABLE", document.file_name, str(document.id))


# T-08 の状態遷移（06-data-model.md）。[*] → 未読込 / スキップ は行を足すときだけ
DOCUMENT_TRANSITIONS = {("未読込", "読込中"), ("読込中", "読込済"), ("読込中", "読込失敗")}


def move_document(session: Session, run_id: str, document_id: uuid.UUID, to: str) -> RunDocument:
    """書類の読込状態を変える。表に無い遷移は INVALID_ARGUMENT で拒む（TC-136）。"""
    state = session.get(RunDocument, (run_id, document_id), with_for_update=True)
    if state is None:
        raise ToolError("DOC_NOT_IN_RUN", str(document_id))
    if (state.status, to) not in DOCUMENT_TRANSITIONS:
        raise ToolError("INVALID_ARGUMENT", f"読込状態は {state.status} から {to} に変えられません")
    state.status = to
    state.skip_reason = None
    state.updated_at = datetime.now(UTC)
    return state

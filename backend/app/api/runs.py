"""F-08 エージェントの実行（API-11 実行の開始、API-12 実行の状態、API-13 実行の中止）。"""

import time
import uuid
from datetime import UTC, datetime

from fastapi import APIRouter, BackgroundTasks, Request
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.agent.job import start_job
from app.agent.trace import new_run_id
from app.api.case_detail import RunDetail
from app.api.cases import CaseSummary, load_case_for_update, summarize
from app.api.deps import AuthUser, Db
from app.api.documents import CaseWithRerun, case_with_rerun
from app.api.errors import ApiError
from app.config import resolve_from_root
from app.db.history import record_case_history
from app.db.models import Case, Document, Run, RunDocument

router = APIRouter(prefix="/api/v1/cases/{case_id}")

MAX_RUNNING = 3  # R-08-6
CANCEL_WAIT_SECONDS = 10.0  # R-08-5
DISCARD_MESSAGE = "再実行すると手修正の内容が破棄されます。了承してください"


class RunStartInput(BaseModel):
    version: int
    discard_edits: bool = False


class RunStartOut(BaseModel):
    run_id: str
    case: CaseWithRerun


class ExecutionStatusOut(BaseModel):
    case_status: str
    run: RunDetail | None
    version: int


class CancelOut(BaseModel):
    case: CaseSummary
    run: RunDetail


def _latest_run(db: Session, case_id: uuid.UUID) -> Run | None:
    return db.scalar(
        select(Run).where(Run.case_id == case_id).order_by(Run.started_at.desc()).limit(1)
    )


@router.post("/runs", status_code=202, response_model=RunStartOut)
def start_run(
    case_id: uuid.UUID,
    body: RunStartInput,
    request: Request,
    background: BackgroundTasks,
    user: AuthUser,
    db: Db,
) -> RunStartOut:
    """API-11。数えてから書くまでを、実行中の行のロックで直列にする（R-08-6）。"""
    case = load_case_for_update(db, case_id, body.version)
    if case.status == "実行中":
        raise ApiError("E-STATE", "この案件は実行中です")
    if case.status == "確定済み":
        raise ApiError("E-STATE", "確定を解除すると再実行できます")
    if case.status == "確認中" and not body.discard_edits:
        raise ApiError(
            "E-VALIDATION",
            DISCARD_MESSAGE,
            [{"field": "discard_edits", "rule": "R-08-3", "message": DISCARD_MESSAGE}],
        )
    uploaded = db.scalar(
        select(func.count())
        .select_from(Document)
        .where(Document.case_id == case.id, Document.parent_document_id.is_(None))
    )
    if not uploaded:
        raise ApiError("E-STATE", "書類を 1 つ以上上げてください")
    db.execute(select(func.pg_advisory_xact_lock(8_000_011)))  # 開始どうしを直列にする
    running = db.scalar(select(func.count()).select_from(Run).where(Run.status == "実行中"))
    if (running or 0) >= MAX_RUNNING:
        raise ApiError("E-RUN-LIMIT")

    settings = request.app.state.settings
    run_id = new_run_id()
    db.add(
        Run(
            id=run_id,
            case_id=case.id,
            status="実行中",
            phase="読み込み",
            trace_path=f"{settings['TRACE_DIR'].rstrip('/')}/{run_id}.jsonl",
            started_by=user.id,
        )
    )
    db.flush()
    for document_id in db.scalars(select(Document.id).where(Document.case_id == case.id)):
        db.add(RunDocument(run_id=run_id, document_id=document_id, status="未読込"))
    case.status = "実行中"
    case.version += 1
    case.updated_at = datetime.now(UTC)
    record_case_history(
        db, case_id=case.id, user_id=user.id, action_type="run_started", after={"run_id": run_id}
    )
    db.flush()
    state = request.app.state
    background.add_task(
        start_job,
        state.jobs,
        state.engine,
        run_id,
        resolve_from_root(settings["DOCUMENT_STORAGE_DIR"]),
        state.agent,
        state.run_limits,
    )
    return RunStartOut(run_id=run_id, case=case_with_rerun(db, case))


@router.get("/execution-status", response_model=ExecutionStatusOut)
def execution_status(case_id: uuid.UUID, user: AuthUser, db: Db) -> ExecutionStatusOut:
    """API-12。実行中ならその実行、そうでなければ最新の実行。"""
    case = db.get(Case, case_id)
    if case is None:
        raise ApiError("E-NOT-FOUND")
    run = _latest_run(db, case.id)
    return ExecutionStatusOut(
        case_status=case.status,
        run=RunDetail.model_validate(run, from_attributes=True) if run else None,
        version=case.version,
    )


@router.post("/runs/current/cancel", response_model=CancelOut)
def cancel_run(case_id: uuid.UUID, request: Request, user: AuthUser, db: Db) -> CancelOut:
    """API-13。中止の要求を別のトランザクションで確定し、JOB-01 が止まるまで最大 10 秒待つ。"""
    case = db.get(Case, case_id)
    if case is None:
        raise ApiError("E-NOT-FOUND")
    run_id = db.scalar(select(Run.id).where(Run.case_id == case.id, Run.status == "実行中"))
    if case.status != "実行中" or run_id is None:
        raise ApiError("E-STATE", "実行中ではありません")
    engine = request.app.state.engine
    with Session(engine) as session, session.begin():  # JOB-01 から見えるように、先に確定する
        run = session.get(Run, run_id, with_for_update=True)
        if run is None or run.status != "実行中":
            raise ApiError("E-STATE", "実行中ではありません")
        run.cancel_requested = True
        record_case_history(
            session,
            case_id=case.id,
            user_id=user.id,
            action_type="run_cancelled",
            after={"run_id": run_id},
        )

    deadline = time.monotonic() + CANCEL_WAIT_SECONDS
    while True:
        with Session(engine) as session:
            stopped = session.get(Run, run_id)
            refreshed = session.get(Case, case_id)
            if stopped is not None and refreshed is not None and stopped.status != "実行中":
                return CancelOut(
                    case=summarize(session, refreshed),
                    run=RunDetail.model_validate(stopped, from_attributes=True),
                )
        if time.monotonic() >= deadline:
            raise ApiError("E-INTERNAL")
        time.sleep(0.1)

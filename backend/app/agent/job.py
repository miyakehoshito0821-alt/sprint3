"""JOB-01 エージェントの実行（07-api-ipo.md §4 の手順）。

API-11 が実行ごとに専用のスレッドで起動する。エージェント本体は差し替えられる関数（AgentFn）で、
ツールを呼び、TOOL-12 が ok を返せば成功（手順 5 は TOOL-12 が行う）。
止まったときは手順 6 で失敗にする。
"""

import asyncio
import threading
import time
import uuid
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path

from sqlalchemy import Engine, delete, select
from sqlalchemy.orm import Session

from app.agent.control import RunControl, RunLimits, Shutdown, Stop
from app.agent.tools.context import RunContext, ToolError, move_document
from app.agent.trace import TraceWriter
from app.config import resolve_from_root
from app.db.models import Case, ItemLine, Run
from app.logging import log

AgentFn = Callable[[RunContext, RunControl, TraceWriter], Awaitable[None]]
STOPPING_TOOL_ERRORS = {"FILE_UNREADABLE", "ROW_LIMIT"}
NOT_FINISHED = "完了の判定（TOOL-12）に至らずに終わった"


@dataclass
class JobRegistry:
    """動いている JOB-01 のスレッド。サーバーの停止のときに止めて待つ。"""

    shutdown: threading.Event = field(default_factory=threading.Event)
    threads: dict[str, threading.Thread] = field(default_factory=dict)
    lock: threading.Lock = field(default_factory=threading.Lock)

    def stop_all(self, timeout: float = 15.0) -> None:
        self.shutdown.set()
        with self.lock:
            threads = list(self.threads.values())
        for thread in threads:
            thread.join(timeout)


def fail_run(
    engine: Engine,
    run_id: str,
    code: str,
    detail: str | None = None,
    unreadable_document: str | None = None,
) -> bool:
    """手順 6。実行中でなければ何もしない（T-07 の表に無い遷移は起こさない）。"""
    with Session(engine) as session, session.begin():
        run = session.get(Run, run_id, with_for_update=True)
        if run is None or run.status != "実行中":
            return False
        if unreadable_document is not None:
            try:
                move_document(session, run_id, uuid.UUID(unreadable_document), "読込失敗")
            except ToolError:
                pass  # 読込中でなかった書類は、状態をそのまま残す
        now = datetime.now(UTC)
        run.status, run.failure_code, run.failure_detail = "失敗", code, detail
        run.finished_at = now
        session.execute(delete(ItemLine).where(ItemLine.run_id == run_id))  # T-09〜T-12
        case = session.get(Case, run.case_id, with_for_update=True)
        if case is not None:
            case.status = "失敗"
            case.version += 1
            case.updated_at = now
        return True


def _wait_for_run(engine: Engine, run_id: str, seconds: float = 5.0) -> Run | None:
    """API-11 のトランザクションが確定するまで待つ（JOB-01 は応答のあとに起動するため）。"""
    deadline = time.monotonic() + seconds
    while True:
        with Session(engine) as session:
            run = session.scalar(select(Run).where(Run.id == run_id))
            if run is not None:
                session.expunge(run)
                return run
        if time.monotonic() >= deadline:
            return None
        time.sleep(0.05)


async def run_job(
    engine: Engine,
    run_id: str,
    document_root: Path,
    agent: AgentFn,
    limits: RunLimits,
    shutdown: threading.Event,
) -> None:
    run = _wait_for_run(engine, run_id)
    if run is None:
        log("error", "JOB-01 が実行を見つけられません", run_id=run_id)
        return
    ctx = RunContext(engine=engine, run_id=run_id, case_id=run.case_id, document_root=document_root)
    control = RunControl(engine, run_id, limits, shutdown)
    trace = TraceWriter(resolve_from_root(run.trace_path))
    trace.write("run_started", run_id=run_id)
    failure: tuple[str, str | None, str | None] | None = None
    try:
        try:
            await asyncio.wait_for(agent(ctx, control, trace), timeout=limits.timeout_seconds)
        except Exception:
            control.raise_pending()  # ツールの中で預かった停止があれば、それを理由にする
            raise
    except Shutdown:
        trace.write("run_interrupted", reason="サーバーの停止")
        return
    except Stop as stop:
        failure = (stop.code, stop.detail, stop.document_id)
    except ToolError as error:
        if error.code in STOPPING_TOOL_ERRORS:
            detail = error.message if error.code == "FILE_UNREADABLE" else None
            failure = (error.code, detail, error.document_id)
        else:
            failure = ("LLM_API_ERROR", None, None)
            log(
                "error",
                "JOB-01 でツールのエラーが止まらずに上がった",
                run_id=run_id,
                code=error.code,
            )
    except TimeoutError:
        failure = ("TIMEOUT", None, None)
    except Exception as error:  # 予期しない失敗も、実行を失敗にして残す
        log("error", "JOB-01 が予期しない失敗で止まりました", run_id=run_id, error=repr(error))
        failure = ("LLM_API_ERROR", None, None)
    if failure is None:
        with Session(engine) as session:
            finished = session.get(Run, run_id)
            if finished is not None and finished.status == "実行中":
                trace.write("run_not_finished", reason=NOT_FINISHED)
                failure = ("LLM_API_ERROR", None, None)
    if failure is not None:
        code, detail, document = failure
        fail_run(engine, run_id, code, detail, document)
        trace.write("run_failed", failure_code=code, detail=detail)
    else:
        trace.write("run_finished")


def start_job(
    registry: JobRegistry,
    engine: Engine,
    run_id: str,
    document_root: Path,
    agent: AgentFn,
    limits: RunLimits,
) -> threading.Thread:
    def target() -> None:
        try:
            asyncio.run(run_job(engine, run_id, document_root, agent, limits, registry.shutdown))
        finally:
            with registry.lock:
                registry.threads.pop(run_id, None)

    thread = threading.Thread(target=target, name=f"job-{run_id}", daemon=True)
    with registry.lock:
        registry.threads[run_id] = thread
    thread.start()
    return thread

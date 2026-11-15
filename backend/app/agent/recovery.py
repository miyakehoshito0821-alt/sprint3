"""JOB-02 中断した実行の回復（07-api-ipo.md §4）。FastAPI の起動時に 1 回。

実行中のまま残った実行を失敗（INTERRUPTED）にし、その実行の T-09〜T-12 を消し（T-08 は残す。
ADR-005）、案件を失敗にする（current_run_id は変えない）。
"""

from sqlalchemy import Engine, select
from sqlalchemy.orm import Session

from app.agent.job import fail_run
from app.db.models import Run
from app.logging import log


def recover_interrupted_runs(engine: Engine) -> list[str]:
    try:
        with Session(engine) as session:
            running = list(session.scalars(select(Run.id).where(Run.status == "実行中")))
        recovered = [run_id for run_id in running if fail_run(engine, run_id, "INTERRUPTED")]
    except Exception as error:  # 失敗は起動のログに残し、起動は続ける
        log("error", "JOB-02 で中断した実行を回復できませんでした", error=repr(error))
        return []
    if recovered:
        log("info", "中断した実行を失敗にしました", runs=recovered)
    return recovered

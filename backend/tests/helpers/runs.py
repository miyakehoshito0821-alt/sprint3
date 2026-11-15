"""実行の準備（結合テスト用）。

実行の開始（T-07 と T-08 の登録）は Task 19 のハーネスが行う。それまでは SQL で用意する。
"""

import uuid
from pathlib import Path

from fastapi.testclient import TestClient
from sqlalchemy import Engine, text
from sqlalchemy.orm import Session

from app.agent.tools.context import RunContext, move_document


def new_case(client: TestClient, name: str, files: list[Path]) -> str:
    response = client.post("/api/v1/cases", json={"name": name, "received_date": "2026-11-13"})
    case_id: str = response.json()["case"]["id"]
    response = client.post(
        f"/api/v1/cases/{case_id}/documents",
        data={"version": "1"},
        files=[("files", (path.name, path.read_bytes())) for path in files],
    )
    assert response.status_code == 201, response.text
    return case_id


def start_run(engine: Engine, case_id: str, tmp_path: Path) -> RunContext:
    """実行を 1 つ作り、その時点の案件の書類を T-08 に未読込で登録する（Task 19 の代わり）。"""
    run_id = f"run_20261115_100000_{uuid.uuid4().hex[:4]}"
    with engine.begin() as connection:
        user_id = connection.execute(text("SELECT id FROM users LIMIT 1")).scalar_one()
        connection.execute(
            text("INSERT INTO runs (id, case_id, trace_path, started_by) VALUES (:r, :c, :t, :u)"),
            {"r": run_id, "c": case_id, "t": str(tmp_path / f"{run_id}.jsonl"), "u": user_id},
        )
        connection.execute(
            text(
                "INSERT INTO run_documents (run_id, document_id)"
                " SELECT :r, id FROM documents WHERE case_id = :c"
            ),
            {"r": run_id, "c": case_id},
        )
    return RunContext(
        engine=engine,
        run_id=run_id,
        case_id=uuid.UUID(case_id),
        document_root=tmp_path / "documents",
    )


def start_reading(ctx: RunContext, doc_id: str) -> None:
    """抽出サブエージェントへの割り当て（ハーネス）の代わりに、書類を読込中にする。"""
    with Session(ctx.engine) as session, session.begin():
        move_document(session, ctx.run_id, uuid.UUID(doc_id), "読込中")

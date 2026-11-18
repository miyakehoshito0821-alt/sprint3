"""F-08 実行の器（API-11〜API-13、JOB-01 の状態管理、JOB-02）。エージェントは決まった手順のスタブ。

TC-042, TC-044, TC-046, TC-047, TC-079, TC-080, TC-095, TC-099（スタブの部分）,
TC-136（T-07・T-08）。
"""

import os
import time
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, text

from app.agent.control import RunLimits
from app.agent.job import AgentFn, fail_run
from app.agent.tools.context import ToolError
from app.agent.tools.finish import finish_run
from app.agent.tools.save import mark_document
from app.main import create_app
from tests.fixtures.generate import FIXTURES_DIR
from tests.helpers.agents import ScriptedAgent
from tests.helpers.runs import new_case, start_reading, start_run
from tests.integration.conftest import APP_ORIGIN, login

BOOK = FIXTURES_DIR / "samples" / "01" / "ItemList_K-Plant_Piping.xlsx"
BROKEN = FIXTURES_DIR / "special" / "broken.pdf"


@pytest.fixture
def make_client(engine: Engine, tmp_path: Path) -> Iterator[Callable[[AgentFn], TestClient]]:
    clients: list[TestClient] = []

    def make(agent: AgentFn, limits: RunLimits | None = None) -> TestClient:
        env = {
            **os.environ,
            "APP_ORIGIN": APP_ORIGIN,
            "DOCUMENT_STORAGE_DIR": str(tmp_path / "documents"),
            "TRACE_DIR": str(tmp_path / "traces"),
        }
        app = create_app(env=env, engine=engine, agent=agent, run_limits=limits)
        client = TestClient(app, base_url=APP_ORIGIN, headers={"Origin": APP_ORIGIN})
        client.__enter__()  # lifespan（JOB-02）を動かす
        clients.append(client)
        login(client)
        return client

    yield make
    for client in clients:  # 停止で JOB-01 のスレッドを止めて待つ
        client.__exit__(None, None, None)


def wait_until(check: Callable[[], Any], seconds: float = 10.0) -> Any:
    deadline = time.monotonic() + seconds
    while True:
        result = check()
        if result:
            return result
        if time.monotonic() >= deadline:
            raise AssertionError("時間内に期待した状態になりませんでした")
        time.sleep(0.05)


def status(client: TestClient, case_id: str) -> dict[str, Any]:
    response = client.get(f"/api/v1/cases/{case_id}/execution-status")
    assert response.status_code == 200, response.text
    body: dict[str, Any] = response.json()
    return body


def version_of(client: TestClient, case_id: str) -> int:
    return int(status(client, case_id)["version"])


def start(client: TestClient, case_id: str, **body: Any) -> Any:
    return client.post(
        f"/api/v1/cases/{case_id}/runs", json={"version": version_of(client, case_id), **body}
    )


def wait_for_case(client: TestClient, case_id: str, case_status: str) -> dict[str, Any]:
    found: dict[str, Any] = wait_until(
        lambda: (s := status(client, case_id))["case_status"] == case_status and s
    )
    return found


def test_tc042_phases_advance_in_order_and_the_case_becomes_reviewing(
    make_client: Callable[..., TestClient],
) -> None:
    agent = ScriptedAgent(gated=True)
    client = make_client(agent)
    case_id = new_case(client, "段階の案件", [BOOK])

    response = start(client, case_id)

    assert response.status_code == 202, response.text
    body = response.json()
    assert body["run_id"].startswith("run_") and body["case"]["status"] == "実行中"
    seen = []
    for phase in ("読み込み", "抽出", "検証", "自己修正"):
        wait_until(lambda p=phase: (status(client, case_id)["run"] or {}).get("phase") == p)
        seen.append(phase)
        agent.release()
    done = wait_for_case(client, case_id, "確認中")
    assert seen == ["読み込み", "抽出", "検証", "自己修正"]
    assert done["run"]["phase"] == "完了" and done["run"]["status"] == "成功"
    assert done["run"]["id"] == body["run_id"]


def test_tc044_rerun_of_a_reviewing_case_needs_consent(
    make_client: Callable[..., TestClient], engine: Engine
) -> None:
    client = make_client(ScriptedAgent())
    case_id = new_case(client, "再実行の案件", [BOOK])
    assert start(client, case_id).status_code == 202
    before = wait_for_case(client, case_id, "確認中")

    refused = start(client, case_id)

    assert refused.status_code == 400
    assert refused.json()["error"]["code"] == "E-VALIDATION"
    assert refused.json()["error"]["details"][0]["message"] == (
        "再実行すると手修正の内容が破棄されます。了承してください"
    )
    after = status(client, case_id)
    assert after["case_status"] == "確認中" and after["version"] == before["version"]
    assert after["run"]["id"] == before["run"]["id"]

    accepted = start(client, case_id, discard_edits=True)

    assert accepted.status_code == 202, accepted.text
    wait_until(lambda: status(client, case_id)["run"]["id"] == accepted.json()["run_id"])
    wait_for_case(client, case_id, "確認中")


def test_tc046_operations_are_refused_while_running_and_cancel_fails_the_run(
    make_client: Callable[..., TestClient], engine: Engine
) -> None:
    agent = ScriptedAgent(gated=True)
    client = make_client(agent)
    case_id = new_case(client, "実行中の案件", [BOOK])
    run_id = start(client, case_id).json()["run_id"]
    version = version_of(client, case_id)
    document_id = client.get(f"/api/v1/cases/{case_id}").json()["documents"][0]["id"]

    refused = [
        client.patch(
            f"/api/v1/cases/{case_id}",
            json={
                "name": "変える",
                "received_date": "2026-11-13",
                "customer_names": [],
                "version": version,
            },
        ),
        client.post(
            f"/api/v1/cases/{case_id}/documents",
            data={"version": str(version)},
            files=[("files", (BOOK.name, BOOK.read_bytes()))],
        ),
        client.delete(f"/api/v1/cases/{case_id}/documents/{document_id}?version={version}"),
        client.delete(f"/api/v1/cases/{case_id}"),
        client.post(f"/api/v1/cases/{case_id}/runs", json={"version": version}),
    ]

    assert [(r.status_code, r.json()["error"]["code"]) for r in refused] == [(409, "E-STATE")] * 5
    assert refused[4].json()["error"]["message"] == "この案件は実行中です"

    cancelled = client.post(f"/api/v1/cases/{case_id}/runs/current/cancel")

    assert cancelled.status_code == 200, cancelled.text
    body = cancelled.json()
    assert body["case"]["status"] == "失敗"
    assert body["run"]["id"] == run_id
    assert (body["run"]["status"], body["run"]["failure_code"]) == ("失敗", "CANCELLED")
    with engine.connect() as connection:
        history = (
            connection.execute(
                text(
                    "SELECT action_type FROM case_histories WHERE case_id = :c ORDER BY created_at"
                ),
                {"c": case_id},
            )
            .scalars()
            .all()
        )
    assert history[-2:] == ["run_started", "run_cancelled"]
    again = client.post(f"/api/v1/cases/{case_id}/runs/current/cancel")
    assert again.status_code == 409 and again.json()["error"]["message"] == "実行中ではありません"
    agent.gated = False
    assert start(client, case_id).status_code == 202  # 失敗からはすぐ再実行できる
    wait_for_case(client, case_id, "確認中")


def test_tc047_tc099_three_cases_run_at_the_same_time(
    make_client: Callable[..., TestClient],
) -> None:
    client = make_client(ScriptedAgent(delay=0.3))
    cases = [new_case(client, f"同時の案件 {n}", [BOOK]) for n in range(3)]

    responses = [start(client, case_id) for case_id in cases]

    assert [r.status_code for r in responses] == [202, 202, 202]
    for case_id in cases:
        assert wait_for_case(client, case_id, "確認中")["run"]["status"] == "成功"


def test_tc079_a_fourth_run_is_refused(make_client: Callable[..., TestClient]) -> None:
    client = make_client(ScriptedAgent(gated=True))
    running = [new_case(client, f"実行中 {n}", [BOOK]) for n in range(3)]
    fourth = new_case(client, "4 件目", [BOOK])
    for case_id in running:
        assert start(client, case_id).status_code == 202
    version = version_of(client, fourth)

    response = client.post(f"/api/v1/cases/{fourth}/runs", json={"version": version})

    assert response.status_code == 409
    assert response.json()["error"] == {
        "code": "E-RUN-LIMIT",
        "message": (
            "同時に実行できるのは 3 案件までです。ほかの案件の実行が終わってから始めてください"
        ),
        "details": [],
    }
    after = status(client, fourth)
    assert after["case_status"] == "未実行" and after["version"] == version and after["run"] is None


def test_tc080_a_confirmed_case_cannot_run(
    make_client: Callable[..., TestClient], engine: Engine
) -> None:
    client = make_client(ScriptedAgent())
    case_id = new_case(client, "確定済みの案件", [BOOK])
    with engine.begin() as connection:
        connection.execute(
            text("UPDATE cases SET status = '確定済み' WHERE id = :c"), {"c": case_id}
        )

    response = start(client, case_id)

    assert response.status_code == 409
    assert response.json()["error"]["message"] == "確定を解除すると再実行できます"


def test_a_case_without_documents_cannot_run(make_client: Callable[..., TestClient]) -> None:
    client = make_client(ScriptedAgent())
    case_id = client.post(
        "/api/v1/cases", json={"name": "書類の無い案件", "received_date": "2026-11-13"}
    ).json()["case"]["id"]

    response = start(client, case_id)

    assert response.status_code == 409
    assert response.json()["error"]["message"] == "書類を 1 つ以上上げてください"


def test_an_unreadable_file_fails_the_run_and_keeps_the_reading_states(
    make_client: Callable[..., TestClient], engine: Engine
) -> None:
    client = make_client(ScriptedAgent())
    case_id = new_case(client, "壊れた書類の案件", [BOOK, BROKEN])

    assert start(client, case_id).status_code == 202
    done = wait_for_case(client, case_id, "失敗")

    assert (done["run"]["failure_code"], done["run"]["failure_detail"]) == (
        "FILE_UNREADABLE",
        "broken.pdf",
    )
    with engine.connect() as connection:
        states = dict(
            connection.execute(
                text(
                    "SELECT d.file_name, rd.status FROM run_documents rd"
                    " JOIN documents d ON d.id = rd.document_id WHERE rd.run_id = :r"
                ),
                {"r": done["run"]["id"]},
            ).all()
        )
        lines = connection.execute(
            text("SELECT count(*) FROM item_lines WHERE run_id = :r"), {"r": done["run"]["id"]}
        ).scalar_one()
    assert states == {BOOK.name: "読込済", "broken.pdf": "読込失敗"}  # ADR-005
    assert lines == 0  # 途中の結果は捨てる（R-08-2）


def test_tc095_restart_fails_interrupted_runs(
    client: TestClient, engine: Engine, tmp_path: Path, make_client: Callable[..., TestClient]
) -> None:
    login(client)
    case_id = new_case(client, "中断した案件", [BOOK])
    ctx = start_run(engine, case_id, tmp_path)
    with engine.begin() as connection:
        connection.execute(text("UPDATE cases SET status = '実行中' WHERE id = :c"), {"c": case_id})
        connection.execute(
            text(
                "INSERT INTO item_lines (id, case_id, run_id, line_no)"
                " VALUES (gen_random_uuid(), :c, :r, 1)"
            ),
            {"c": case_id, "r": ctx.run_id},
        )

    restarted = make_client(ScriptedAgent())  # 起動し直す（JOB-02）

    after = status(restarted, case_id)
    assert after["case_status"] == "失敗"
    assert (after["run"]["status"], after["run"]["failure_code"]) == ("失敗", "INTERRUPTED")
    assert after["run"]["finished_at"] is not None
    with engine.connect() as connection:
        lines = connection.execute(
            text("SELECT count(*) FROM item_lines WHERE run_id = :r"), {"r": ctx.run_id}
        ).scalar_one()
        documents = connection.execute(
            text("SELECT count(*) FROM run_documents WHERE run_id = :r"), {"r": ctx.run_id}
        ).scalar_one()
    assert lines == 0 and documents == 1


def test_tc136_runs_and_reading_states_refuse_transitions_not_in_the_table(
    client: TestClient, engine: Engine, tmp_path: Path
) -> None:
    login(client)
    case_id = new_case(client, "遷移の案件", [BOOK])
    ctx = start_run(engine, case_id, tmp_path)
    doc_id = client.get(f"/api/v1/cases/{case_id}").json()["documents"][0]["id"]

    with pytest.raises(ToolError) as skipped:  # 未読込 → 読込済 は表に無い
        mark_document(ctx, doc_id, "読込済")
    start_reading(ctx, doc_id)
    with pytest.raises(ToolError) as skip_state:  # 読込中 → スキップ は表に無い
        mark_document(ctx, doc_id, "スキップ")
    mark_document(ctx, doc_id, "読込済")
    with pytest.raises(ToolError) as back:  # 読込済 → 読込中 は表に無い
        start_reading(ctx, doc_id)

    assert {e.value.code for e in (skipped, skip_state, back)} == {"INVALID_ARGUMENT"}

    assert fail_run(engine, ctx.run_id, "CANCELLED") is True
    assert fail_run(engine, ctx.run_id, "TIMEOUT") is False  # 失敗 → 失敗 は起こさない
    with pytest.raises(ToolError):  # 失敗 → 成功 は表に無い
        finish_run(ctx)
    with engine.connect() as connection:
        run = connection.execute(
            text("SELECT status, failure_code FROM runs WHERE id = :r"), {"r": ctx.run_id}
        ).one()
    assert tuple(run) == ("失敗", "CANCELLED")

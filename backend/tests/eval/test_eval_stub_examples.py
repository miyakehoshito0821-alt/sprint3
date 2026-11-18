"""修正の例をサブエージェントに渡す（EVAL-13、F-17、ADR-011）。TC-152, TC-153。

本物の AG-01 を組み立て、LLM だけをスクリプトに差し替える。
サブエージェントへの入力を記録して確かめる。
"""

import uuid
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from claude_agent_sdk import SdkMcpTool
from fastapi.testclient import TestClient
from sqlalchemy import Engine, text

from app.agent.client import Runner
from app.agent.orchestrator import make_ag01
from tests.eval.test_eval_stub import SAMPLES, finished, run_case
from tests.helpers.llm import Llm, ScriptRunner
from tests.helpers.stub_scripts import NORMAL

pytestmark = pytest.mark.stub

FILES = [SAMPLES / "05" / "ItemList_P-Refinery.xlsx", SAMPLES / "05" / "TechSpec_P-Refinery.pdf"]


def recording_ag01(seen: list[tuple[str, dict[str, Any]]]) -> Any:
    """NORMAL のスクリプトで動かし、役割ごとの入力（payload）を記録する。"""

    def factory(role: str, tools: list[SdkMcpTool[Any]], payload: dict[str, Any]) -> Runner:
        seen.append((role, payload))
        script = NORMAL[role]
        if role == "orchestrator":
            return ScriptRunner(script, tools, 10)

        async def run(llm: Llm) -> None:
            await script(llm, payload)

        return ScriptRunner(run, tools, 10)

    return make_ag01("stub", factory)


def add_example(
    engine: Engine,
    case_id: str,
    minutes_ago: int,
    field: str = "od",
    before: str | None = "114.3",
    after: str | None = "4.5",
    reason: str | None = None,
) -> None:
    with engine.begin() as connection:
        user_id = connection.execute(text("SELECT id FROM users LIMIT 1")).scalar_one()
        connection.execute(
            text(
                "INSERT INTO correction_examples (id, case_id, user_id, field_name, before_value,"
                " after_value, reason, standard, document_kind, created_at)"
                " VALUES (:id, :c, :u, :f, :b, :a, :r, 'API 5L', 'xlsx', :t)"
            ),
            {
                "id": uuid.uuid4(),
                "c": case_id,
                "u": user_id,
                "f": field,
                "b": before,
                "a": after,
                "r": reason,
                "t": datetime.now(UTC) - timedelta(minutes=minutes_ago),
            },
        )


def other_case(client: TestClient) -> str:
    case_id: str = client.post(
        "/api/v1/cases",
        json={"name": f"例の元の案件 {uuid.uuid4().hex[:4]}", "received_date": "2026-11-18"},
    ).json()["case"]["id"]
    return case_id


def test_tc152_examples_reach_the_extractor_and_rereader_but_not_the_orchestrator(
    make_client: Callable[..., TestClient], engine: Engine
) -> None:
    seen: list[tuple[str, dict[str, Any]]] = []
    client = make_client(recording_ag01(seen))
    source = other_case(client)
    add_example(engine, source, 10, "wt", "6.02", "7.11", "図面で確認")
    add_example(engine, source, 5, "qty", "40", "42", None)

    case_id, _ = run_case(client, "例を受け取る案件", FILES)
    assert finished(client, case_id)["case"]["status"] == "確認中"

    roles = {role for role, _ in seen}
    assert {"orchestrator", "extractor", "rereader"} <= roles
    common = {"standard": "API 5L", "document_kind": "xlsx"}
    expected = [
        {"item": "qty", "before": "40", "after": "42", "reason": None, **common},
        {"item": "wt", "before": "6.02", "after": "7.11", "reason": "図面で確認", **common},
    ]
    for role, payload in seen:
        if role == "orchestrator":
            assert payload == {}  # オーケストレーターには渡さない（R-17-4）
        else:
            assert payload["past_corrections"] == expected  # 新しい順。元の案件の ID は渡さない


def test_tc152_at_most_30_examples_newest_first_and_the_same_correction_once(
    make_client: Callable[..., TestClient], engine: Engine
) -> None:
    seen: list[tuple[str, dict[str, Any]]] = []
    client = make_client(recording_ag01(seen))
    source = other_case(client)
    for n in range(31):
        add_example(engine, source, 100 - n, "qty", str(n), str(n + 1))
    add_example(engine, source, 0, "qty", "30", "31", "同じ修正の新しい方")

    case_id, _ = run_case(client, "例の上限", FILES)
    finished(client, case_id)

    payload = next(p for role, p in seen if role == "extractor")
    corrections = payload["past_corrections"]
    assert len(corrections) == 30
    assert corrections[0] == {
        "item": "qty",
        "before": "30",
        "after": "31",
        "reason": "同じ修正の新しい方",
        "standard": "API 5L",
        "document_kind": "xlsx",
    }
    assert [c["before"] for c in corrections].count("30") == 1
    assert corrections[-1]["before"] == "1"  # 最も古い 0 は 30 件から外れる


def test_tc153_examples_of_a_deleted_case_are_not_passed(
    make_client: Callable[..., TestClient], engine: Engine
) -> None:
    seen: list[tuple[str, dict[str, Any]]] = []
    client = make_client(recording_ag01(seen))
    source = other_case(client)
    add_example(engine, source, 5)
    assert client.delete(f"/api/v1/cases/{source}").status_code == 204

    case_id, _ = run_case(client, "削除のあとの案件", FILES)
    finished(client, case_id)

    assert all(p["past_corrections"] == [] for role, p in seen if role != "orchestrator")

"""操作の記録（N-10）と上限のちょうど（N-04）。TC-106、TC-100 の行の部分。

T-14 の 10 種類の操作と T-13 の 3 種類の項目の操作のすべてに、操作者と日時が残ることを確かめる。
実行の開始・中止は、止められるスタブのエージェントで行う（LLM は呼ばない）。
"""

import os
import time
import uuid
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, text

from app.main import create_app
from tests.conftest import APP_ORIGIN
from tests.fixtures.generate import FIXTURES_DIR
from tests.helpers.agents import ScriptedAgent
from tests.helpers.files import xlsx_bytes
from tests.helpers.review import items_of, make_reviewed
from tests.integration.conftest import login

BOOK = FIXTURES_DIR / "samples" / "01" / "ItemList_K-Plant_Piping.xlsx"
CASE_ACTIONS = {
    "case_created",
    "case_updated",
    "document_added",
    "document_removed",
    "line_added",
    "line_deleted",
    "confirmed",
    "unconfirmed",
    "run_started",
    "run_cancelled",
}


@pytest.fixture
def gated_client(engine: Engine, tmp_path: Path) -> Iterator[TestClient]:
    env = {
        **os.environ,
        "APP_ORIGIN": APP_ORIGIN,
        "DOCUMENT_STORAGE_DIR": str(tmp_path / "documents"),
        "TRACE_DIR": str(tmp_path / "traces"),
    }
    app = create_app(env=env, engine=engine, agent=ScriptedAgent(gated=True))
    with TestClient(app, base_url=APP_ORIGIN, headers={"Origin": APP_ORIGIN}) as client:
        login(client)
        yield client


def version_of(client: TestClient, case_id: str) -> int:
    version: int = client.get(f"/api/v1/cases/{case_id}").json()["case"]["version"]
    return version


def ok(response: Any) -> Any:
    assert response.status_code < 300, response.text
    return response


def test_tc106_all_ten_case_operations_and_item_operations_keep_operator_and_time(
    gated_client: TestClient, engine: Engine, tmp_path: Path
) -> None:
    client = gated_client
    # 案件の登録・変更、書類の追加・外す、実行の開始・中止
    case_id = ok(
        client.post("/api/v1/cases", json={"name": "記録の案件", "received_date": "2026-11-16"})
    ).json()["case"]["id"]
    ok(
        client.patch(
            f"/api/v1/cases/{case_id}",
            json={
                "version": 1,
                "name": "記録の案件 改",
                "received_date": "2026-11-16",
                "customer_names": [],
            },
        )
    )
    added = ok(
        client.post(
            f"/api/v1/cases/{case_id}/documents",
            data={"version": str(version_of(client, case_id))},
            files=[
                ("files", (BOOK.name, BOOK.read_bytes())),
                ("files", ("外す.xlsx", xlsx_bytes())),
            ],
        )
    ).json()["documents"]
    removed = next(d["id"] for d in added if d["file_name"] == "外す.xlsx")
    ok(
        client.delete(
            f"/api/v1/cases/{case_id}/documents/{removed}?version={version_of(client, case_id)}"
        )
    )
    ok(client.post(f"/api/v1/cases/{case_id}/runs", json={"version": version_of(client, case_id)}))
    ok(client.post(f"/api/v1/cases/{case_id}/runs/current/cancel"))

    # 行の追加・削除、値の手修正・候補・確認済み、確定・解除（確認中の案件で）
    reviewed = make_reviewed(client, engine, tmp_path)
    other = reviewed["case_id"]
    body = items_of(client, other)
    first, mail_line = body["lines"][0]["item_id"], body["lines"][2]["item_id"]
    line = ok(
        client.post(f"/api/v1/cases/{other}/items", json={"version": version_of(client, other)})
    ).json()["line"]
    ok(
        client.delete(
            f"/api/v1/cases/{other}/items/{line['item_id']}?version={version_of(client, other)}"
        )
    )
    ok(
        client.patch(
            f"/api/v1/cases/{other}/items/{first}/fields/qty",
            json={"version": version_of(client, other), "value": "130"},
        )
    )
    with engine.begin() as connection:  # 食い違いの候補を 1 つ用意する
        field_id = connection.execute(
            text("SELECT id FROM line_fields WHERE item_line_id = :l AND field_name = 'unit'"),
            {"l": first},
        ).scalar_one()
        candidate = uuid.uuid4()
        connection.execute(
            text(
                "INSERT INTO field_conflicts (id, line_field_id, candidate_value, document_id,"
                " location) VALUES (:id, :f, 'pcs', :d, '本文 7 行目')"
            ),
            {"id": candidate, "f": field_id, "d": reviewed["mail"]},
        )
    ok(
        client.patch(
            f"/api/v1/cases/{other}/items/{first}/fields/unit",
            json={"version": version_of(client, other), "candidate_id": str(candidate)},
        )
    )
    ok(
        client.post(
            f"/api/v1/cases/{other}/items/{mail_line}/fields/deliv/confirmations",
            json={"version": version_of(client, other), "comment": "別途回答"},
        )
    )
    with engine.begin() as connection:  # 残りの未解消を片付けてから確定する
        connection.execute(
            text(
                "UPDATE line_fields SET confirmed_comment = '確認', confirmed_at = now(),"
                " confirmed_by = (SELECT id FROM users LIMIT 1)"
                " WHERE judgement <> 'ok' AND confirmed_at IS NULL"
            )
        )
    ok(client.post(f"/api/v1/cases/{other}/confirm", json={"version": version_of(client, other)}))
    ok(
        client.post(
            f"/api/v1/cases/{other}/unconfirm",
            json={"version": version_of(client, other), "reason": "訂正"},
        )
    )

    with engine.connect() as connection:
        case_rows = connection.execute(
            text(
                "SELECT h.action_type, u.display_name, h.created_at FROM case_histories h"
                " JOIN users u ON u.id = h.user_id"
            )
        ).all()
        field_rows = connection.execute(
            text(
                "SELECT h.action_type, u.display_name, h.created_at FROM field_histories h"
                " JOIN users u ON u.id = h.user_id"
            )
        ).all()
    assert {action for action, _, _ in case_rows} == CASE_ACTIONS
    assert {action for action, _, _ in field_rows} == {"edit", "pick_candidate", "confirm"}
    assert all(name and created for _, name, created in [*case_rows, *field_rows])


def test_tc100_exactly_200_lines_are_accepted_and_the_201st_is_refused(
    client: TestClient, engine: Engine, reviewed: dict[str, Any]
) -> None:
    case_id = reviewed["case_id"]
    with engine.begin() as connection:  # 199 行にする
        user_id = connection.execute(text("SELECT id FROM users LIMIT 1")).scalar_one()
        for no in range(4, 200):
            connection.execute(
                text(
                    "INSERT INTO item_lines (id, case_id, run_id, line_no, is_manually_added,"
                    " added_by, added_at) VALUES (:id, :c, :r, :n, true, :u, now())"
                ),
                {
                    "id": uuid.uuid4(),
                    "c": case_id,
                    "r": reviewed["run"].run_id,
                    "n": no,
                    "u": user_id,
                },
            )

    started = time.monotonic()
    two_hundredth = client.post(
        f"/api/v1/cases/{case_id}/items", json={"version": version_of(client, case_id)}
    )
    two_hundred_first = client.post(
        f"/api/v1/cases/{case_id}/items", json={"version": version_of(client, case_id)}
    )

    assert two_hundredth.status_code == 201, two_hundredth.text
    assert two_hundredth.json()["line"]["line_no"] == 200
    assert two_hundred_first.status_code == 409
    assert two_hundred_first.json()["error"]["message"] == "品目は 200 行までです"
    assert time.monotonic() - started < 10

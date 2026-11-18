"""確定と確定解除（API-21・API-22、07-api-ipo.md）。

TC-060, TC-061, TC-062, TC-063, TC-064, TC-082, TC-083。
確認中の案件は tests/helpers/review.py（1 行目 .xlsx、2 行目 PDF、3 行目 .eml の納期が空欄で警告）。
"""

from typing import Any

from fastapi.testclient import TestClient
from sqlalchemy import Engine, text

from tests.helpers.files import xlsx_bytes
from tests.helpers.review import BOOK, MAIL, SPEC, items_of


def resolve_all(engine: Engine, run_id: str) -> None:
    """未解消の項目をすべて確認済みにする（R-06-4）。"""
    with engine.begin() as connection:
        connection.execute(
            text(
                "UPDATE line_fields SET confirmed_comment = '確認済み', confirmed_at = now(),"
                " confirmed_by = (SELECT id FROM users LIMIT 1)"
                " WHERE judgement <> 'ok' AND confirmed_at IS NULL"
                " AND item_line_id IN (SELECT id FROM item_lines WHERE run_id = :r)"
            ),
            {"r": run_id},
        )


def version_of(client: TestClient, case_id: str) -> int:
    version: int = client.get(f"/api/v1/cases/{case_id}").json()["case"]["version"]
    return version


def confirm(client: TestClient, case_id: str, version: int) -> Any:
    return client.post(f"/api/v1/cases/{case_id}/confirm", json={"version": version})


def unconfirm(client: TestClient, case_id: str, version: int, reason: str) -> Any:
    return client.post(
        f"/api/v1/cases/{case_id}/unconfirm", json={"version": version, "reason": reason}
    )


def versions(engine: Engine, case_id: str) -> list[tuple[Any, ...]]:
    with engine.connect() as connection:
        return [
            tuple(row)
            for row in connection.execute(
                text(
                    "SELECT v.version_no, v.line_count, u.display_name, v.confirmed_at IS NOT NULL,"
                    " v.unconfirm_reason, v.unconfirmed_at IS NOT NULL, v.snapshot_data"
                    " FROM case_versions v JOIN users u ON u.id = v.confirmed_by"
                    " WHERE v.case_id = :c ORDER BY v.version_no"
                ),
                {"c": case_id},
            )
        ]


def operator(engine: Engine) -> str:
    with engine.connect() as connection:
        name: str = connection.execute(
            text("SELECT display_name FROM users ORDER BY login_name LIMIT 1")
        ).scalar_one()
    return name


def state_error(response: Any) -> str:
    assert response.status_code == 409, response.text
    body = response.json()["error"]
    assert body["code"] == "E-STATE"
    message: str = body["message"]
    return message


# ---------------------------------------------------------------- API-21


def test_tc060_a_remaining_warning_blocks_confirming_until_it_is_confirmed(
    client: TestClient, engine: Engine, reviewed: dict[str, Any]
) -> None:
    case_id = reviewed["case_id"]
    body = items_of(client, case_id)
    remaining = body["unresolved_count"]["warn"] + body["unresolved_count"]["check"]

    blocked = confirm(client, case_id, body["case"]["version"])
    resolve_all(engine, reviewed["run"].run_id)
    allowed = confirm(client, case_id, body["case"]["version"])

    assert state_error(blocked) == (
        f"要確認・警告が {remaining} 件残っています。値を直すか「確認済み」にすると確定できます"
    )
    assert allowed.status_code == 200, allowed.text


def test_tc082_changed_documents_block_confirming_until_rerun(
    client: TestClient, engine: Engine, reviewed: dict[str, Any]
) -> None:
    case_id = reviewed["case_id"]
    resolve_all(engine, reviewed["run"].run_id)
    added = client.post(
        f"/api/v1/cases/{case_id}/documents",
        data={"version": str(version_of(client, case_id))},
        files=[("files", ("追加.xlsx", xlsx_bytes()))],
    )
    assert added.status_code == 201, added.text

    response = confirm(client, case_id, version_of(client, case_id))

    assert state_error(response) == "書類が変更されたため、再実行が完了するまで確定できません"


def test_tc083_a_case_without_lines_cannot_be_confirmed(
    client: TestClient, engine: Engine, reviewed: dict[str, Any]
) -> None:
    case_id = reviewed["case_id"]
    with engine.begin() as connection:
        connection.execute(text("DELETE FROM item_lines WHERE case_id = :c"), {"c": case_id})

    response = confirm(client, case_id, version_of(client, case_id))

    assert state_error(response) == "品目が 0 行のままでは確定できません"


def test_tc061_confirming_freezes_v1_with_its_time_and_operator(
    client: TestClient, engine: Engine, reviewed: dict[str, Any]
) -> None:
    case_id = reviewed["case_id"]
    resolve_all(engine, reviewed["run"].run_id)
    version = version_of(client, case_id)

    response = confirm(client, case_id, version)

    assert response.status_code == 200, response.text
    out = response.json()
    assert out["version_no"] == 1
    assert out["case"]["status"] == "確定済み" and out["case"]["latest_version_no"] == 1
    assert out["case"]["version"] == version + 1
    [(no, line_count, name, timed, reason, undone, snapshot)] = versions(engine, case_id)
    assert (no, line_count, name, timed, reason, undone) == (
        1,
        3,
        operator(engine),
        True,
        None,
        False,
    )
    rows = snapshot["rows"]
    assert [len(row) for row in rows] == [13, 13, 13]
    assert rows[0][:5] == [1, "Line Pipe", "API 5L", "X52", "168.30"]
    assert rows[0][12] == f"{BOOK.name} Item List!E5"  # 引用元列（R-13-5）
    assert rows[1][12] == f"{SPEC.name} 1 ページ 表 1 の 3 行目"
    assert rows[2][12] == f"{MAIL.name} 本文 7 行目"
    with engine.connect() as connection:
        first, history = connection.execute(
            text(
                "SELECT c.first_confirmed_at IS NOT NULL, h.after_data FROM cases c"
                " JOIN case_histories h ON h.case_id = c.id AND h.action_type = 'confirmed'"
                " WHERE c.id = :c"
            ),
            {"c": case_id},
        ).one()
    assert first is True and history == {"version_no": 1}


def test_tc061_a_manually_added_line_is_labelled_manual_input_in_the_snapshot(
    client: TestClient, engine: Engine, reviewed: dict[str, Any]
) -> None:
    case_id = reviewed["case_id"]
    added = client.post(
        f"/api/v1/cases/{case_id}/items", json={"version": version_of(client, case_id)}
    )
    assert added.status_code == 201, added.text
    resolve_all(engine, reviewed["run"].run_id)

    response = confirm(client, case_id, version_of(client, case_id))

    assert response.status_code == 200, response.text
    rows = versions(engine, case_id)[0][6]["rows"]
    assert rows[3][0] == 4 and rows[3][12] == "手入力"
    assert rows[3][1:12] == [None] * 11


def test_api21_rejects_a_second_press_and_cases_not_in_review(
    client: TestClient, engine: Engine, reviewed: dict[str, Any]
) -> None:
    case_id = reviewed["case_id"]
    resolve_all(engine, reviewed["run"].run_id)
    version = version_of(client, case_id)
    confirm(client, case_id, version)

    twice = confirm(client, case_id, version)
    again = confirm(client, case_id, version + 1)
    fresh = client.post(
        "/api/v1/cases", json={"name": "未実行の案件", "received_date": "2026-11-16"}
    ).json()["case"]
    not_run = confirm(client, fresh["id"], fresh["version"])

    assert twice.json()["error"]["code"] == "E-STALE"
    assert state_error(again) == "確認中の案件だけ確定できます"
    assert state_error(not_run) == "確認中の案件だけ確定できます"
    assert len(versions(engine, case_id)) == 1


def test_tc062_a_confirmed_case_cannot_change_values_documents_or_case_info(
    client: TestClient, engine: Engine, reviewed: dict[str, Any]
) -> None:
    case_id = reviewed["case_id"]
    resolve_all(engine, reviewed["run"].run_id)
    first_line = items_of(client, case_id)["lines"][0]["item_id"]
    confirm(client, case_id, version_of(client, case_id))
    version = version_of(client, case_id)

    value = client.patch(
        f"/api/v1/cases/{case_id}/items/{first_line}/fields/qty",
        json={"version": version, "value": "1"},
    )
    document = client.post(
        f"/api/v1/cases/{case_id}/documents",
        data={"version": str(version)},
        files=[("files", ("追加.xlsx", xlsx_bytes()))],
    )
    info = client.patch(
        f"/api/v1/cases/{case_id}",
        json={
            "version": version,
            "name": "変えた名前",
            "received_date": "2026-11-16",
            "customer_names": [],
        },
    )

    for response in (value, document, info):
        assert response.status_code == 409, response.text
        assert response.json()["error"]["code"] == "E-STATE"
    assert client.get(f"/api/v1/cases/{case_id}").json()["case"]["name"] == "確認中の案件"


# ---------------------------------------------------------------- API-22


def test_tc063_unconfirming_needs_a_reason(
    client: TestClient, engine: Engine, reviewed: dict[str, Any]
) -> None:
    case_id = reviewed["case_id"]
    resolve_all(engine, reviewed["run"].run_id)
    confirm(client, case_id, version_of(client, case_id))

    response = unconfirm(client, case_id, version_of(client, case_id), "   ")

    assert response.status_code == 400
    error = response.json()["error"]
    assert (error["code"], error["message"]) == ("E-VALIDATION", "理由を入力してください")
    assert client.get(f"/api/v1/cases/{case_id}").json()["case"]["status"] == "確定済み"


def test_tc064_unconfirming_and_confirming_again_makes_v2_and_keeps_v1(
    client: TestClient, engine: Engine, reviewed: dict[str, Any]
) -> None:
    case_id = reviewed["case_id"]
    resolve_all(engine, reviewed["run"].run_id)
    confirm(client, case_id, version_of(client, case_id))

    undone = unconfirm(client, case_id, version_of(client, case_id), "  顧客から数量の訂正  ")
    assert undone.status_code == 200, undone.text
    assert undone.json()["case"]["status"] == "確認中"
    first_line = items_of(client, case_id)["lines"][0]["item_id"]
    edited = client.patch(
        f"/api/v1/cases/{case_id}/items/{first_line}/fields/qty",
        json={"version": version_of(client, case_id), "value": "130"},
    )
    assert edited.status_code == 200, edited.text
    again = confirm(client, case_id, version_of(client, case_id))

    assert again.status_code == 200, again.text
    assert again.json()["version_no"] == 2
    v1, v2 = versions(engine, case_id)
    assert (v1[0], v1[4], v1[5]) == (1, "顧客から数量の訂正", True)
    assert (v2[0], v2[4], v2[5]) == (2, None, False)
    qty = 8  # 13 列のうち数量の位置（No の次から 11 項目）
    assert v1[6]["rows"][0][qty] == "120" and v2[6]["rows"][0][qty] == "130"
    with engine.connect() as connection:
        history = connection.execute(
            text(
                "SELECT before_data FROM case_histories"
                " WHERE case_id = :c AND action_type = 'unconfirmed'"
            ),
            {"c": case_id},
        ).scalar_one()
    assert history == {"version_no": 1, "reason": "顧客から数量の訂正"}


def test_api22_rejects_cases_that_are_not_confirmed(
    client: TestClient, reviewed: dict[str, Any]
) -> None:
    case_id = reviewed["case_id"]

    response = unconfirm(client, case_id, version_of(client, case_id), "理由")

    assert state_error(response) == "確定済みの案件だけ確定を解除できます"

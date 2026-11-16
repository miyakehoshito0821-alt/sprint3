"""行の追加と削除（API-19・API-20、07-api-ipo.md）。TC-054, TC-055。

確認中の案件は tests/helpers/review.py（1 行目 .xlsx、2 行目 PDF、3 行目 .eml）。
"""

import re
import uuid
from typing import Any

from fastapi.testclient import TestClient
from sqlalchemy import Engine, text

from tests.helpers.review import FIELDS, items_of

REQUIRED = {
    "od": "外径 (mm)",
    "wt": "肉厚 (mm)",
    "grade": "グレード",
    "qty": "数量",
    "deliv": "納期",
}


def add_line(client: TestClient, reviewed: dict[str, Any], version: int) -> Any:
    return client.post(f"/api/v1/cases/{reviewed['case_id']}/items", json={"version": version})


def delete_line(client: TestClient, reviewed: dict[str, Any], item_id: str, version: int) -> Any:
    return client.delete(
        f"/api/v1/cases/{reviewed['case_id']}/items/{item_id}", params={"version": version}
    )


def case_histories(engine: Engine, case_id: str) -> list[tuple[Any, ...]]:
    with engine.connect() as connection:
        return [
            tuple(row)
            for row in connection.execute(
                text(
                    "SELECT h.action_type, h.before_data, h.after_data, u.display_name,"
                    " h.created_at IS NOT NULL FROM case_histories h"
                    " JOIN users u ON u.id = h.user_id"
                    " WHERE h.case_id = :c AND h.action_type IN ('line_added', 'line_deleted')"
                    " ORDER BY h.created_at"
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


# ---------------------------------------------------------------- API-19


def test_tc055_an_added_line_is_labelled_as_manual_input_with_the_operator_and_time(
    client: TestClient, engine: Engine, reviewed: dict[str, Any]
) -> None:
    before = items_of(client, reviewed["case_id"])

    response = add_line(client, reviewed, before["case"]["version"])

    assert response.status_code == 201, response.text
    out = response.json()
    line = out["line"]
    assert line["line_no"] == 4 and line["is_manually_added"] is True
    assert re.fullmatch(
        rf"手入力（{re.escape(operator(engine))}、\d{{4}}-\d{{2}}-\d{{2}} \d{{2}}:\d{{2}}）",
        line["source_label"],
    )
    assert [f["field_name"] for f in line["fields"]] == FIELDS
    warned = {f["field_name"]: f["reason"] for f in line["fields"] if f["judgement"] == "warn"}
    assert warned == {name: f"必須項目「{label}」が空欄です" for name, label in REQUIRED.items()}
    assert all(f["value"] is None for f in line["fields"])
    assert out["unresolved_count"]["warn"] == before["unresolved_count"]["warn"] + 5
    assert out["new_version"] == before["case"]["version"] + 1
    after = items_of(client, reviewed["case_id"])
    assert after["lines"][3]["source_label"] == line["source_label"]


def test_api19_rejects_a_case_that_is_not_in_review_and_the_201st_line(
    client: TestClient, engine: Engine, reviewed: dict[str, Any]
) -> None:
    version = items_of(client, reviewed["case_id"])["case"]["version"]
    with engine.begin() as connection:  # 200 行にする
        user_id = connection.execute(text("SELECT id FROM users LIMIT 1")).scalar_one()
        for no in range(4, 201):
            connection.execute(
                text(
                    "INSERT INTO item_lines (id, case_id, run_id, line_no, is_manually_added,"
                    " added_by, added_at) VALUES (:id, :c, :r, :n, true, :u, now())"
                ),
                {
                    "id": uuid.uuid4(),
                    "c": reviewed["case_id"],
                    "r": reviewed["run"].run_id,
                    "n": no,
                    "u": user_id,
                },
            )

    full = add_line(client, reviewed, version)
    stale = add_line(client, reviewed, version - 1)
    with engine.begin() as connection:
        connection.execute(
            text("UPDATE cases SET status = '確定済み' WHERE id = :c"), {"c": reviewed["case_id"]}
        )
    confirmed = add_line(client, reviewed, version)

    assert full.status_code == 409
    assert full.json()["error"]["message"] == "品目は 200 行までです"
    assert stale.json()["error"]["code"] == "E-STALE"
    assert confirmed.json()["error"]["message"] == (
        "確定済みの版は変更できません。確定を解除してください"
    )


# ---------------------------------------------------------------- API-20


def test_api20_deletes_a_line_renumbers_the_rest_and_keeps_its_contents_in_the_history(
    client: TestClient, engine: Engine, reviewed: dict[str, Any]
) -> None:
    before = items_of(client, reviewed["case_id"])
    target = before["lines"][1]  # PDF の行

    response = delete_line(client, reviewed, target["item_id"], before["case"]["version"])

    assert response.status_code == 200, response.text
    out = response.json()
    assert out["deleted_item_id"] == target["item_id"]
    assert out["renumbered"] == [{"item_id": before["lines"][2]["item_id"], "line_no": 2}]
    assert out["new_version"] == before["case"]["version"] + 1
    after = items_of(client, reviewed["case_id"])
    assert [(ln["item_id"], ln["line_no"]) for ln in after["lines"]] == [
        (before["lines"][0]["item_id"], 1),
        (before["lines"][2]["item_id"], 2),
    ]
    assert out["unresolved_count"] == after["unresolved_count"]
    [(action, before_data, after_data, name, timed)] = case_histories(engine, reviewed["case_id"])
    assert (action, after_data, name, timed) == ("line_deleted", None, operator(engine), True)
    assert before_data["line_no"] == 2
    od = before_data["fields"]["od"]
    assert (od["value"], od["judgement"]) == ("114.30", target["fields"][3]["judgement"])
    assert od["citations"] == [
        {"file_name": "TechSpec_P-Refinery.pdf", "location": "1 ページ 表 1 の 3 行目", "page": 1}
    ]


def test_api20_rechecks_duplicates_after_a_delete(
    client: TestClient, engine: Engine, reviewed: dict[str, Any]
) -> None:
    body = items_of(client, reviewed["case_id"])
    first = body["lines"][0]
    # 1 行目と同じ品目の行を手で足して、重複（e）にする
    added = add_line(client, reviewed, body["case"]["version"]).json()
    version = added["new_version"]
    for field in ("desc", "std", "grade", "od", "wt", "qty", "deliv"):
        value = first["fields"][FIELDS.index(field)]["value"]
        response = client.patch(
            f"/api/v1/cases/{reviewed['case_id']}/items/{added['line']['item_id']}/fields/{field}",
            json={"version": version, "value": value},
        )
        assert response.status_code == 200, response.text
        version = response.json()["new_version"]
    duplicated = items_of(client, reviewed["case_id"])["lines"][0]["fields"][FIELDS.index("od")]
    assert duplicated["judgement"] == "check"

    response = delete_line(client, reviewed, added["line"]["item_id"], version)

    assert response.status_code == 200, response.text
    affected = {(f["item_id"], f["field_name"]): f for f in response.json()["affected_fields"]}
    assert affected[(first["item_id"], "od")]["judgement"] == "ok"


def test_api20_rejects_unknown_lines_and_cases_not_in_review(
    client: TestClient, engine: Engine, reviewed: dict[str, Any]
) -> None:
    body = items_of(client, reviewed["case_id"])
    version = body["case"]["version"]

    missing = delete_line(client, reviewed, str(uuid.uuid4()), version)
    with engine.begin() as connection:
        connection.execute(
            text("UPDATE cases SET status = '確定済み' WHERE id = :c"), {"c": reviewed["case_id"]}
        )
    confirmed = delete_line(client, reviewed, body["lines"][0]["item_id"], version)

    assert missing.status_code == 404
    assert confirmed.status_code == 409 and confirmed.json()["error"]["code"] == "E-STATE"


def test_tc054_editing_adding_and_deleting_are_all_kept_with_operator_time_and_values(
    client: TestClient, engine: Engine, reviewed: dict[str, Any]
) -> None:
    body = items_of(client, reviewed["case_id"])
    first = body["lines"][0]["item_id"]
    edited = client.patch(
        f"/api/v1/cases/{reviewed['case_id']}/items/{first}/fields/qty",
        json={"version": body["case"]["version"], "value": "130"},
    ).json()
    added = add_line(client, reviewed, edited["new_version"]).json()

    delete_line(client, reviewed, added["line"]["item_id"], added["new_version"])

    name = operator(engine)
    with engine.connect() as connection:
        edit = connection.execute(
            text(
                "SELECT h.before_value, h.after_value, u.display_name, h.created_at IS NOT NULL"
                " FROM field_histories h JOIN line_fields f ON f.id = h.line_field_id"
                " JOIN users u ON u.id = h.user_id WHERE f.item_line_id = :l"
            ),
            {"l": first},
        ).one()
    assert tuple(edit) == ("120", "130", name, True)
    rows = case_histories(engine, reviewed["case_id"])
    assert [(r[0], r[3], r[4]) for r in rows] == [
        ("line_added", name, True),
        ("line_deleted", name, True),
    ]
    assert rows[0][2] == {"line_no": 4}
    assert rows[1][1]["line_no"] == 4

"""修正の例の蓄積（F-17、API-17、T-17、ADR-011）。TC-151, TC-162、TC-137 の T-17。"""

import uuid
from typing import Any

from fastapi.testclient import TestClient
from sqlalchemy import Engine, text

from tests.helpers.review import items_of


def field_url(reviewed: dict[str, Any], item_id: str, field: str) -> str:
    return f"/api/v1/cases/{reviewed['case_id']}/items/{item_id}/fields/{field}"


def version_of(client: TestClient, case_id: str) -> int:
    version: int = client.get(f"/api/v1/cases/{case_id}").json()["case"]["version"]
    return version


def examples(engine: Engine) -> list[tuple[Any, ...]]:
    with engine.connect() as connection:
        return [
            tuple(row)
            for row in connection.execute(
                text(
                    "SELECT e.field_name, e.before_value, e.after_value, e.reason, e.standard,"
                    " e.document_kind, u.display_name, e.created_at IS NOT NULL, e.case_id::text"
                    " FROM correction_examples e JOIN users u ON u.id = e.user_id"
                    " ORDER BY e.created_at"
                )
            )
        ]


def operator(engine: Engine) -> str:
    with engine.connect() as connection:
        name: str = connection.execute(
            text("SELECT display_name FROM users ORDER BY login_name LIMIT 1")
        ).scalar_one()
    return name


def test_tc151_edits_and_picks_are_kept_as_examples_but_confirmations_are_not(
    client: TestClient, engine: Engine, reviewed: dict[str, Any]
) -> None:
    case_id = reviewed["case_id"]
    body = items_of(client, case_id)
    first, pdf_line, mail_line = (line["item_id"] for line in body["lines"])
    edited = client.patch(
        field_url(reviewed, first, "qty"),
        json={"version": body["case"]["version"], "value": "130", "reason": " 図面で確認 "},
    )
    assert edited.status_code == 200, edited.text
    candidate = uuid.uuid4()
    with engine.begin() as connection:  # PDF の行の数量に食い違いの候補を 1 つ
        field_id = connection.execute(
            text(
                "UPDATE line_fields SET value = NULL, judgement = 'warn', rule = 'd',"
                " reason = '食い違い' WHERE item_line_id = :l AND field_name = 'qty' RETURNING id"
            ),
            {"l": pdf_line},
        ).scalar_one()
        connection.execute(
            text(
                "INSERT INTO field_conflicts (id, line_field_id, candidate_value, document_id,"
                " location) VALUES (:id, :f, '122', :d, '1 ページ')"
            ),
            {"id": candidate, "f": field_id, "d": reviewed["spec"]},
        )
    picked = client.patch(
        field_url(reviewed, pdf_line, "qty"),
        json={"version": version_of(client, case_id), "candidate_id": str(candidate)},
    )
    assert picked.status_code == 200, picked.text
    confirmed = client.post(
        f"{field_url(reviewed, mail_line, 'deliv')}/confirmations",
        json={"version": version_of(client, case_id), "comment": "別途回答"},
    )
    assert confirmed.status_code == 200, confirmed.text

    name = operator(engine)
    assert examples(engine) == [
        ("qty", "120", "130", "図面で確認", "API 5L", "xlsx", name, True, case_id),
        ("qty", None, "122", None, "API 5L", "pdf", name, True, case_id),
    ]


def test_tc162_the_reason_is_kept_in_the_history_and_may_be_left_out(
    client: TestClient, engine: Engine, reviewed: dict[str, Any]
) -> None:
    case_id = reviewed["case_id"]
    first = items_of(client, case_id)["lines"][0]["item_id"]
    url = field_url(reviewed, first, "qty")

    with_reason = client.patch(
        url, json={"version": version_of(client, case_id), "value": "130", "reason": "図面で確認"}
    )
    without = client.patch(url, json={"version": version_of(client, case_id), "value": "140"})
    too_long = client.patch(
        url, json={"version": version_of(client, case_id), "value": "150", "reason": "x" * 501}
    )

    assert with_reason.status_code == 200 and without.status_code == 200
    assert too_long.status_code == 400
    assert too_long.json()["error"]["code"] == "E-VALIDATION"
    histories = client.get(f"{url}/detail").json()["histories"]
    assert [(h["after_value"], h["comment"]) for h in histories] == [
        ("130", "図面で確認"),
        ("140", None),
    ]
    assert [row[3] for row in examples(engine)] == ["図面で確認", None]


def test_tc137_examples_survive_line_deletion_and_go_with_the_case(
    client: TestClient, engine: Engine, reviewed: dict[str, Any]
) -> None:
    case_id = reviewed["case_id"]
    first = items_of(client, case_id)["lines"][0]["item_id"]
    client.patch(
        field_url(reviewed, first, "qty"),
        json={"version": version_of(client, case_id), "value": "130"},
    )

    deleted = client.delete(
        f"/api/v1/cases/{case_id}/items/{first}", params={"version": version_of(client, case_id)}
    )
    assert deleted.status_code == 200, deleted.text
    assert len(examples(engine)) == 1  # 行を消しても例は残る
    assert client.delete(f"/api/v1/cases/{case_id}").status_code == 204
    assert examples(engine) == []  # 案件の削除で消える（R-17-6）

"""項目の手修正と確認済み（API-17・API-18、07-api-ipo.md）。

TC-053, TC-056, TC-057, TC-058, TC-059, TC-081, TC-136 の T-10。
確認中の案件は tests/helpers/review.py（1 行目 .xlsx、2 行目 PDF、3 行目 .eml）。
3 行目の納期は空欄で警告。
"""

import uuid
from typing import Any

from fastapi.testclient import TestClient
from sqlalchemy import Engine, text

from tests.helpers.review import FIELDS, SPEC, items_of


def base_url(reviewed: dict[str, Any], item_id: str, field: str) -> str:
    return f"/api/v1/cases/{reviewed['case_id']}/items/{item_id}/fields/{field}"


def first_line(client: TestClient, reviewed: dict[str, Any]) -> tuple[str, int]:
    body = items_of(client, reviewed["case_id"])
    return body["lines"][0]["item_id"], body["case"]["version"]


def cell(body: dict[str, Any], item_id: str, field: str) -> dict[str, Any]:
    for line in body["lines"]:
        if line["item_id"] == item_id:
            return dict(line["fields"][FIELDS.index(field)])
    raise AssertionError(item_id)


def edit(
    client: TestClient, reviewed: dict[str, Any], item_id: str, field: str, **body: Any
) -> Any:
    return client.patch(base_url(reviewed, item_id, field), json=body)


def histories(engine: Engine, item_id: str, field: str) -> list[tuple[Any, ...]]:
    with engine.connect() as connection:
        return [
            tuple(row)
            for row in connection.execute(
                text(
                    "SELECT h.action_type, h.before_value, h.after_value, h.comment, u.display_name"
                    " FROM field_histories h JOIN line_fields f ON f.id = h.line_field_id"
                    " JOIN users u ON u.id = h.user_id"
                    " WHERE f.item_line_id = :l AND f.field_name = :f ORDER BY h.created_at"
                ),
                {"l": item_id, "f": field},
            )
        ]


def operator(engine: Engine) -> str:
    with engine.connect() as connection:
        name: str = connection.execute(
            text("SELECT display_name FROM users ORDER BY login_name LIMIT 1")
        ).scalar_one()
    return name


# ---------------------------------------------------------------- API-17


def test_tc053_fixing_the_wall_thickness_turns_the_dimension_warning_ok(
    client: TestClient, engine: Engine, reviewed: dict[str, Any]
) -> None:
    item_id, version = first_line(client, reviewed)

    broken = edit(client, reviewed, item_id, "wt", version=version, value="5.54")
    assert broken.status_code == 200, broken.text
    out = broken.json()
    judged = {(f["item_id"], f["field_name"]): f for f in out["affected_fields"]}
    assert judged[(item_id, "wt")]["judgement"] == "warn"
    assert judged[(item_id, "wt")]["manually_edited"] is True
    assert judged[(item_id, "od")]["judgement"] == "warn"  # 組み合わせなので外径も
    assert out["new_version"] == version + 1

    fixed = edit(client, reviewed, item_id, "wt", version=version + 1, value="7.11")

    assert fixed.status_code == 200, fixed.text
    after = {(f["item_id"], f["field_name"]): f for f in fixed.json()["affected_fields"]}
    assert after[(item_id, "wt")]["judgement"] == "ok"
    assert after[(item_id, "wt")]["value"] == "7.11"
    assert after[(item_id, "od")]["judgement"] == "ok"
    body = items_of(client, reviewed["case_id"])
    assert body["unresolved_count"] == fixed.json()["unresolved_count"]
    assert cell(body, item_id, "wt")["manually_edited"] is True
    name = operator(engine)
    assert histories(engine, item_id, "wt") == [  # R-10-2
        ("edit", "7.11", "5.54", None, name),
        ("edit", "5.54", "7.11", None, name),
    ]


def test_api17_an_emptied_required_item_becomes_a_blank_warning(
    client: TestClient, reviewed: dict[str, Any]
) -> None:
    item_id, version = first_line(client, reviewed)

    response = edit(client, reviewed, item_id, "qty", version=version, value=None)

    assert response.status_code == 200, response.text
    qty = cell(items_of(client, reviewed["case_id"]), item_id, "qty")
    assert (qty["value"], qty["judgement"], qty["reason"]) == (
        None,
        "warn",
        "必須項目「数量」が空欄です",
    )


def test_tc081_outside_diameter_must_be_a_number_in_mm(
    client: TestClient, reviewed: dict[str, Any]
) -> None:
    item_id, version = first_line(client, reviewed)

    response = edit(client, reviewed, item_id, "od", version=version, value='6 5/8"')

    assert response.status_code == 400
    error = response.json()["error"]
    message = "外径・肉厚は mm の数字で入力してください（小数第 2 位まで）"
    assert error["code"] == "E-VALIDATION" and error["message"] == message
    assert error["details"] == [{"field": "value", "rule": "R-10-4", "message": message}]
    assert cell(items_of(client, reviewed["case_id"]), item_id, "od")["value"] == "168.30"


def test_api17_rejects_both_or_neither_of_value_and_candidate_and_too_long_values(
    client: TestClient, reviewed: dict[str, Any]
) -> None:
    item_id, version = first_line(client, reviewed)

    both = edit(
        client, reviewed, item_id, "qty", version=version, value="1", candidate_id=str(uuid.uuid4())
    )
    neither = edit(client, reviewed, item_id, "qty", version=version)
    long = edit(client, reviewed, item_id, "rem", version=version, value="x" * 201)

    for response in (both, neither, long):
        assert response.status_code == 400, response.text
        assert response.json()["error"]["code"] == "E-VALIDATION"


def test_tc056_cannot_edit_outside_review_or_with_an_old_version(
    client: TestClient, engine: Engine, reviewed: dict[str, Any]
) -> None:
    item_id, version = first_line(client, reviewed)

    stale = edit(client, reviewed, item_id, "qty", version=version - 1, value="1")
    with engine.begin() as connection:
        connection.execute(
            text("UPDATE cases SET status = '確定済み' WHERE id = :c"), {"c": reviewed["case_id"]}
        )
    confirmed = edit(client, reviewed, item_id, "qty", version=version, value="1")

    assert stale.status_code == 409 and stale.json()["error"]["code"] == "E-STALE"
    assert confirmed.status_code == 409
    assert confirmed.json()["error"]["message"] == (
        "確定済みの版は変更できません。確定を解除してください"
    )
    with engine.connect() as connection:
        qty = connection.execute(
            text("SELECT value FROM line_fields WHERE item_line_id = :l AND field_name = 'qty'"),
            {"l": item_id},
        ).scalar_one()
    assert qty == "120"


def test_api17_rejects_unknown_lines_and_candidates(
    client: TestClient, reviewed: dict[str, Any]
) -> None:
    item_id, version = first_line(client, reviewed)

    line = edit(client, reviewed, str(uuid.uuid4()), "qty", version=version, value="1")
    candidate = edit(
        client, reviewed, item_id, "qty", version=version, candidate_id=str(uuid.uuid4())
    )

    assert line.status_code == 404 and candidate.status_code == 404


def test_tc057_picking_a_candidate_fills_the_value_and_is_kept_as_a_manual_edit(
    client: TestClient, engine: Engine, reviewed: dict[str, Any]
) -> None:
    item_id, version = first_line(client, reviewed)
    candidate_id = uuid.uuid4()
    with engine.begin() as connection:  # 書類どうしの食い違い（R-06-6）: 空欄＋候補 2 つ
        field_id = connection.execute(
            text(
                "UPDATE line_fields SET value = NULL, judgement = 'warn', rule = 'd',"
                " reason = '書類どうしで値が食い違います' WHERE item_line_id = :l"
                " AND field_name = 'qty' RETURNING id"
            ),
            {"l": item_id},
        ).scalar_one()
        for cid, value, document, location in (
            (uuid.uuid4(), "120", reviewed["book"], "Item List!H5"),
            (candidate_id, "122", reviewed["spec"], "1 ページ 数量表"),
        ):
            connection.execute(
                text(
                    "INSERT INTO field_conflicts (id, line_field_id, candidate_value, document_id,"
                    " location, page, text_snippet) VALUES (:id, :f, :v, :d, :l, NULL, :v)"
                ),
                {"id": cid, "f": field_id, "v": value, "d": document, "l": location},
            )

    response = edit(
        client, reviewed, item_id, "qty", version=version, candidate_id=str(candidate_id)
    )

    assert response.status_code == 200, response.text
    qty = cell(items_of(client, reviewed["case_id"]), item_id, "qty")
    assert (qty["value"], qty["judgement"], qty["manually_edited"]) == ("122", "ok", True)
    detail = client.get(f"{base_url(reviewed, item_id, 'qty')}/detail").json()
    assert [(c["file_name"], c["location"]) for c in detail["citations"]] == [
        (SPEC.name, "1 ページ 数量表")
    ]  # 選んだ候補の書類・位置が引用元になる（R-10-6）
    assert histories(engine, item_id, "qty") == [
        ("pick_candidate", None, "122", None, operator(engine))
    ]


def test_tc136_editing_a_confirmed_item_clears_the_confirmation(
    client: TestClient, engine: Engine, reviewed: dict[str, Any]
) -> None:
    body = items_of(client, reviewed["case_id"])
    mail_line = body["lines"][2]["item_id"]  # 納期が空欄で警告
    version = body["case"]["version"]
    confirmed = client.post(
        f"{base_url(reviewed, mail_line, 'deliv')}/confirmations",
        json={"version": version, "comment": "納期は別途回答"},
    )
    assert confirmed.status_code == 200, confirmed.text

    response = edit(client, reviewed, mail_line, "deliv", version=version + 1, value="2027-03-01")

    assert response.status_code == 200, response.text
    with engine.connect() as connection:
        row = connection.execute(
            text(
                "SELECT confirmed_comment, confirmed_by, confirmed_at, judgement FROM line_fields"
                " WHERE item_line_id = :l AND field_name = 'deliv'"
            ),
            {"l": mail_line},
        ).one()
    assert tuple(row) == (None, None, None, "ok")


# ---------------------------------------------------------------- API-18


def test_tc059_confirming_records_the_operator_time_and_comment(
    client: TestClient, engine: Engine, reviewed: dict[str, Any]
) -> None:
    body = items_of(client, reviewed["case_id"])
    mail_line = body["lines"][2]["item_id"]
    before = body["unresolved_count"]["warn"]

    response = client.post(
        f"{base_url(reviewed, mail_line, 'deliv')}/confirmations",
        json={"version": body["case"]["version"], "comment": "  納期は別途回答  "},
    )

    assert response.status_code == 200, response.text
    out = response.json()
    assert [(f["field_name"], f["confirmed"]) for f in out["affected_fields"]] == [("deliv", True)]
    assert out["unresolved_count"]["warn"] == before - 1
    assert out["new_version"] == body["case"]["version"] + 1
    detail = client.get(f"{base_url(reviewed, mail_line, 'deliv')}/detail").json()
    assert detail["field"]["confirmed_comment"] == "納期は別途回答"
    assert detail["field"]["confirmed_by_name"] == operator(engine)
    assert detail["field"]["confirmed_at"] is not None
    assert histories(engine, mail_line, "deliv") == [
        ("confirm", None, None, "納期は別途回答", operator(engine))
    ]


def test_tc058_an_empty_comment_still_confirms_and_keeps_the_operator_and_time(
    client: TestClient, engine: Engine, reviewed: dict[str, Any]
) -> None:
    body = items_of(client, reviewed["case_id"])
    mail_line = body["lines"][2]["item_id"]

    response = client.post(
        f"{base_url(reviewed, mail_line, 'deliv')}/confirmations",
        json={"version": body["case"]["version"], "comment": "   "},
    )

    assert response.status_code == 200, response.text
    assert cell(items_of(client, reviewed["case_id"]), mail_line, "deliv")["confirmed"] is True
    detail = client.get(f"{base_url(reviewed, mail_line, 'deliv')}/detail").json()
    assert detail["field"]["confirmed_comment"] is None
    assert detail["field"]["confirmed_by_name"] == operator(engine)
    assert detail["field"]["confirmed_at"] is not None
    assert histories(engine, mail_line, "deliv") == [
        ("confirm", None, None, None, operator(engine))
    ]


def test_tc058_a_comment_may_be_left_out_but_not_longer_than_500(
    client: TestClient, reviewed: dict[str, Any]
) -> None:
    body = items_of(client, reviewed["case_id"])
    mail_line, version = body["lines"][2]["item_id"], body["case"]["version"]
    url = f"{base_url(reviewed, mail_line, 'deliv')}/confirmations"

    too_long = client.post(url, json={"version": version, "comment": "x" * 501})
    omitted = client.post(url, json={"version": version})

    assert too_long.status_code == 400
    assert too_long.json()["error"]["message"] == "入力の内容を確かめてください"
    assert omitted.status_code == 200, omitted.text


def test_api18_rejects_ok_items_and_items_already_confirmed(
    client: TestClient, reviewed: dict[str, Any]
) -> None:
    body = items_of(client, reviewed["case_id"])
    first, mail_line = body["lines"][0]["item_id"], body["lines"][2]["item_id"]
    version = body["case"]["version"]

    ok_item = client.post(
        f"{base_url(reviewed, first, 'desc')}/confirmations",
        json={"version": version, "comment": "確認"},
    )
    client.post(
        f"{base_url(reviewed, mail_line, 'deliv')}/confirmations",
        json={"version": version, "comment": "確認"},
    )
    twice = client.post(
        f"{base_url(reviewed, mail_line, 'deliv')}/confirmations",
        json={"version": version + 1, "comment": "もう一度"},
    )

    for response in (ok_item, twice):
        assert response.status_code == 409, response.text
        assert response.json()["error"] == {
            "code": "E-STATE",
            "message": "この項目は確認済みにする対象ではありません",
            "details": [],
        }

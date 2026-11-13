"""TC-137 データベースの制約（06-data-model.md §3 の CHECK・UNIQUE・FK、§5 の初期データ）。"""

import uuid
from collections.abc import Callable, Mapping

import pytest
from sqlalchemy import Connection, Engine, column, func, select, table, text
from sqlalchemy import insert as sql_insert
from sqlalchemy.exc import IntegrityError


def user_id(connection: Connection) -> uuid.UUID:
    return connection.execute(text("SELECT id FROM users ORDER BY login_name LIMIT 1")).scalar_one()


def insert(connection: Connection, table_name: str, values: Mapping[str, object]) -> None:
    target = table(table_name, *(column(name) for name in values))
    connection.execute(sql_insert(target).values(dict(values)))


def new_case(connection: Connection, name: str = "案件A") -> uuid.UUID:
    case_id = uuid.uuid4()
    insert(
        connection,
        "cases",
        {
            "id": case_id,
            "name": name,
            "received_date": "2026-11-13",
            "due_date": "2026-11-18",
            "created_by": user_id(connection),
        },
    )
    return case_id


def new_document(connection: Connection, case_id: uuid.UUID, size: int = 100) -> uuid.UUID:
    document_id = uuid.uuid4()
    insert(
        connection,
        "documents",
        {
            "id": document_id,
            "case_id": case_id,
            "file_name": "a.xlsx",
            "kind": "xlsx",
            "size_bytes": size,
            "sha256": "0" * 64,
            "storage_path": f"/data/documents/{document_id}",
            "uploaded_by": user_id(connection),
        },
    )
    return document_id


def new_run(
    connection: Connection,
    case_id: uuid.UUID,
    run_id: str = "run_20261113_120000_ab12",
    **overrides: object,
) -> str:
    insert(
        connection,
        "runs",
        {
            "id": run_id,
            "case_id": case_id,
            "trace_path": f"backend/traces/{run_id}.jsonl",
            "started_by": user_id(connection),
            **overrides,
        },
    )
    return run_id


def new_line(
    connection: Connection, case_id: uuid.UUID, run_id: str, line_no: int = 1
) -> uuid.UUID:
    line_id = uuid.uuid4()
    insert(
        connection,
        "item_lines",
        {"id": line_id, "case_id": case_id, "run_id": run_id, "line_no": line_no},
    )
    return line_id


def new_field(connection: Connection, line_id: uuid.UUID, **overrides: object) -> uuid.UUID:
    field_id = uuid.uuid4()
    insert(
        connection,
        "line_fields",
        {"id": field_id, "item_line_id": line_id, "field_name": "od", **overrides},
    )
    return field_id


def new_version(
    connection: Connection, case_id: uuid.UUID, version_no: int = 1, **overrides: object
) -> None:
    insert(
        connection,
        "case_versions",
        {
            "id": uuid.uuid4(),
            "case_id": case_id,
            "version_no": version_no,
            "snapshot_data": "[]",
            "line_count": 1,
            "confirmed_by": user_id(connection),
            **overrides,
        },
    )


def rejects(engine: Engine, action: Callable[[Connection], object]) -> None:
    with pytest.raises(IntegrityError), engine.begin() as connection:
        action(connection)


def test_tc137_seed_has_three_users_with_hashed_passwords_and_four_standards(
    engine: Engine,
) -> None:
    with engine.connect() as connection:
        users = connection.execute(text("SELECT password_hash FROM users")).scalars().all()
        codes = connection.execute(text("SELECT code FROM standards ORDER BY code")).scalars().all()
    assert len(users) == 3
    assert all(h.startswith("$argon2") for h in users)
    assert codes == ["API 5L", "ASTM A106", "ASTM A53", "JIS G3454"]


def test_tc137_case_name_must_be_unique(engine: Engine) -> None:
    with engine.begin() as connection:
        new_case(connection, "重複")
    rejects(engine, lambda c: new_case(c, "重複"))


@pytest.mark.parametrize(
    "name", ["a/b", "a\\b", "a:b", "a*b", "a?b", 'a"b', "a<b", "a>b", "a|b", "", "x" * 101]
)
def test_tc137_case_name_rejects_forbidden_symbols_and_length(engine: Engine, name: str) -> None:
    rejects(engine, lambda c: new_case(c, name))


def test_tc137_uploaded_document_over_20mb_is_rejected(engine: Engine) -> None:
    def action(connection: Connection) -> None:
        new_document(connection, new_case(connection), size=20_971_521)

    rejects(engine, action)


def test_tc137_document_of_exactly_20mb_is_accepted(engine: Engine) -> None:
    with engine.begin() as connection:
        new_document(connection, new_case(connection), size=20_971_520)


def test_tc137_failure_code_must_be_null_unless_failed(engine: Engine) -> None:
    rejects(engine, lambda c: new_run(c, new_case(c), failure_code="TIMEOUT"))


def test_tc137_failed_run_needs_failure_code(engine: Engine) -> None:
    rejects(
        engine, lambda c: new_run(c, new_case(c), status="失敗", finished_at="2026-11-13T03:00:00Z")
    )


def test_tc137_run_id_must_follow_the_format(engine: Engine) -> None:
    rejects(engine, lambda c: new_run(c, new_case(c), run_id="run_bad"))


def test_tc137_non_ok_judgement_needs_a_reason(engine: Engine) -> None:
    def action(connection: Connection) -> None:
        case_id = new_case(connection)
        line_id = new_line(connection, case_id, new_run(connection, case_id))
        new_field(connection, line_id, judgement="warn", rule="b")

    rejects(engine, action)


def test_tc137_unconfirm_columns_must_be_all_set_or_all_null(engine: Engine) -> None:
    rejects(engine, lambda c: new_version(c, new_case(c), unconfirm_reason="理由だけ"))


def test_tc137_line_no_is_unique_within_a_run(engine: Engine) -> None:
    def action(connection: Connection) -> None:
        case_id = new_case(connection)
        run_id = new_run(connection, case_id)
        new_line(connection, case_id, run_id, 1)
        new_line(connection, case_id, run_id, 1)

    rejects(engine, action)


def test_tc137_one_field_per_name_per_line(engine: Engine) -> None:
    def action(connection: Connection) -> None:
        case_id = new_case(connection)
        line_id = new_line(connection, case_id, new_run(connection, case_id))
        new_field(connection, line_id)
        new_field(connection, line_id)

    rejects(engine, action)


def test_tc137_version_no_is_unique_per_case(engine: Engine) -> None:
    def action(connection: Connection) -> None:
        case_id = new_case(connection)
        new_version(connection, case_id, 1)
        new_version(connection, case_id, 1)

    rejects(engine, action)


def test_tc137_deleting_a_case_cascades_to_its_rows(engine: Engine) -> None:
    with engine.begin() as connection:
        case_id = new_case(connection)
        document_id = new_document(connection, case_id)
        run_id = new_run(connection, case_id)
        insert(connection, "run_documents", {"run_id": run_id, "document_id": document_id})
        line_id = new_line(connection, case_id, run_id)
        field_id = new_field(connection, line_id)
        insert(
            connection,
            "field_citations",
            {
                "id": uuid.uuid4(),
                "line_field_id": field_id,
                "document_id": document_id,
                "location": "Sheet1!B5",
            },
        )
        insert(
            connection,
            "field_conflicts",
            {
                "id": uuid.uuid4(),
                "line_field_id": field_id,
                "candidate_value": "1",
                "document_id": document_id,
                "location": "Sheet1!B6",
            },
        )
        insert(
            connection,
            "field_histories",
            {
                "id": uuid.uuid4(),
                "line_field_id": field_id,
                "user_id": user_id(connection),
                "action_type": "edit",
            },
        )
        insert(
            connection,
            "case_histories",
            {
                "id": uuid.uuid4(),
                "case_id": case_id,
                "user_id": user_id(connection),
                "action_type": "case_created",
            },
        )
        new_version(connection, case_id)
        connection.execute(
            text("UPDATE cases SET current_run_id = :r WHERE id = :c"), {"r": run_id, "c": case_id}
        )

    with engine.begin() as connection:
        connection.execute(text("DELETE FROM cases WHERE id = :c"), {"c": case_id})

    tables = [
        "documents",
        "runs",
        "run_documents",
        "item_lines",
        "line_fields",
        "field_citations",
        "field_conflicts",
        "field_histories",
        "case_histories",
        "case_versions",
    ]
    with engine.connect() as connection:
        counts = {
            name: connection.execute(select(func.count()).select_from(table(name))).scalar_one()
            for name in tables
        }
    assert counts == dict.fromkeys(tables, 0)

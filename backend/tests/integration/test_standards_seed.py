"""規格表の投入（06-data-model.md §5 の T-06・T-16、R-06-1 (b)(c)、R-06-2）。

サンプル 5 案件に出てくる正しい寸法・グレードはすべて入り、サンプル 5 の不整合の値は入らない。
"""

import json
import os
from decimal import Decimal
from pathlib import Path
from typing import Any

from sqlalchemy import Engine, create_engine, text
from sqlalchemy.engine import make_url

from app.db.migrate import downgrade_one, upgrade_to_head
from tests.fixtures.generate import FIXTURES_DIR

SEED_DIR = Path(__file__).resolve().parents[2] / "app" / "db" / "seed"
STANDARDS = {"API 5L", "ASTM A106", "ASTM A53", "JIS G3454"}


def sample_lines() -> list[dict[str, Any]]:
    lines: list[dict[str, Any]] = []
    for path in sorted((FIXTURES_DIR / "samples").glob("*/expected.json")):
        lines.extend(json.loads(path.read_text("utf-8"))["lines"])
    return lines


def rule_of(line: dict[str, Any], field: str) -> str | None:
    rule: str | None = line.get("expect", {}).get(field, {}).get("rule")
    return rule


def has_dimension(engine: Engine, standard: str, od: str, wt: str) -> bool:
    with engine.connect() as connection:
        found = connection.execute(
            text(
                "SELECT count(*) FROM standard_dimensions d JOIN standards s"
                " ON s.id = d.standard_id WHERE s.code = :s AND d.od_mm = :od AND d.wt_mm = :wt"
            ),
            {"s": standard, "od": Decimal(od), "wt": Decimal(wt)},
        ).scalar_one()
    return bool(found)


def has_grade(engine: Engine, standard: str, grade: str) -> bool:
    with engine.connect() as connection:
        found = connection.execute(
            text(
                "SELECT count(*) FROM standard_grades g JOIN standards s"
                " ON s.id = g.standard_id WHERE s.code = :s AND g.grade = :g"
            ),
            {"s": standard, "g": grade},
        ).scalar_one()
    return bool(found)


def test_standards_seed_has_every_correct_dimension_in_the_samples(engine: Engine) -> None:
    checked = 0
    for line in sample_lines():
        if line["std"] not in STANDARDS or line["od"] is None or line["wt"] is None:
            continue
        if rule_of(line, "od") == "b" or rule_of(line, "wt") == "b":
            continue
        assert has_dimension(engine, line["std"], line["od"], line["wt"]), line
        checked += 1
    assert checked >= 20


def test_standards_seed_has_every_correct_grade_in_the_samples(engine: Engine) -> None:
    for line in sample_lines():
        if line["std"] in STANDARDS and rule_of(line, "grade") != "c":
            assert has_grade(engine, line["std"], line["grade"]), line


def test_standards_seed_lacks_the_sample_05_mismatches(engine: Engine) -> None:
    assert not has_grade(engine, "ASTM A106", "X52")
    assert not has_dimension(engine, "API 5L", "8.18", "219.1")


def test_standards_seed_csv_files_name_their_sources() -> None:
    for name in ("standard_dimensions.csv", "standard_grades.csv"):
        head = (SEED_DIR / name).read_text("utf-8").splitlines()[0]
        assert head.startswith("# 出どころ:"), name


def test_standards_seed_is_removed_by_downgrade_and_applied_again() -> None:
    base = make_url(os.environ["DATABASE_URL"])
    admin = create_engine(base, isolation_level="AUTOCOMMIT")
    with admin.connect() as connection:
        connection.execute(text("DROP DATABASE IF EXISTS test_salt_pipe_standards WITH (FORCE)"))
        connection.execute(text("CREATE DATABASE test_salt_pipe_standards"))
    url = base.set(database="test_salt_pipe_standards").render_as_string(hide_password=False)

    def counts() -> tuple[int, int, int]:
        scratch = create_engine(url)
        with scratch.connect() as connection:
            standards = connection.execute(text("SELECT count(*) FROM standards")).scalar_one()
            dimensions = connection.execute(
                text("SELECT count(*) FROM standard_dimensions")
            ).scalar_one()
            grades = connection.execute(text("SELECT count(*) FROM standard_grades")).scalar_one()
        scratch.dispose()
        return standards, dimensions, grades

    try:
        upgrade_to_head(url)
        standards, dimensions, grades = counts()
        assert standards == 4 and dimensions > 0 and grades > 0
        downgrade_one(url)  # 0004 確認済みのコメントを任意に（ADR-012）
        downgrade_one(url)  # 0003 規格表の中身
        assert counts() == (4, 0, 0)
        upgrade_to_head(url)
        assert counts() == (4, dimensions, grades)
    finally:
        with admin.connect() as connection:
            connection.execute(text("DROP DATABASE test_salt_pipe_standards WITH (FORCE)"))
        admin.dispose()

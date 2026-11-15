"""T-06・T-16 の規格表を CSV から入れる（06-data-model.md §5、R-06-1 (b)(c)）。

CSV は app/db/seed/ にあり、先頭の # の行に出どころを書いている。

Revision ID: 0003
"""

import csv
import uuid
from decimal import Decimal
from pathlib import Path

import sqlalchemy as sa
from alembic import op

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None

SEED_DIR = Path(__file__).resolve().parents[2] / "app" / "db" / "seed"


def read_csv(name: str) -> list[dict[str, str]]:
    lines = (SEED_DIR / name).read_text("utf-8").splitlines()
    return list(csv.DictReader(line for line in lines if not line.startswith("#")))


def upgrade() -> None:
    connection = op.get_bind()
    rows = connection.execute(sa.text("SELECT code, id FROM standards")).all()
    ids = {code: standard_id for code, standard_id in rows}

    dimensions = sa.table(
        "standard_dimensions",
        sa.column("id", sa.Uuid),
        sa.column("standard_id", sa.Uuid),
        sa.column("od_mm", sa.Numeric),
        sa.column("wt_mm", sa.Numeric),
    )
    op.bulk_insert(
        dimensions,
        [
            {
                "id": uuid.uuid4(),
                "standard_id": ids[row["standard"]],
                "od_mm": Decimal(row["od_mm"]),
                "wt_mm": Decimal(row["wt_mm"]),
            }
            for row in read_csv("standard_dimensions.csv")
        ],
    )

    grades = sa.table(
        "standard_grades",
        sa.column("id", sa.Uuid),
        sa.column("standard_id", sa.Uuid),
        sa.column("grade", sa.Text),
    )
    op.bulk_insert(
        grades,
        [
            {"id": uuid.uuid4(), "standard_id": ids[row["standard"]], "grade": row["grade"]}
            for row in read_csv("standard_grades.csv")
        ],
    )


def downgrade() -> None:
    op.execute("DELETE FROM standard_grades")
    op.execute("DELETE FROM standard_dimensions")

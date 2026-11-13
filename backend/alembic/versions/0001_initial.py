"""T-01〜T-16 と初期データ（利用者 3 名・4 規格）。06-data-model.md §3・§4・§5。

Revision ID: 0001
"""

import os
import uuid

import sqlalchemy as sa
from alembic import op
from argon2 import PasswordHasher

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None

TABLES = [
    "users",
    "sessions",
    "cases",
    "documents",
    "standards",
    "standard_dimensions",
    "standard_grades",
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

DDL = r"""
CREATE TABLE users (
    id uuid PRIMARY KEY,
    login_name text NOT NULL UNIQUE CHECK (char_length(login_name) BETWEEN 1 AND 50),
    display_name text NOT NULL CHECK (char_length(display_name) BETWEEN 1 AND 50),
    password_hash text NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE sessions (
    id uuid PRIMARY KEY,
    user_id uuid NOT NULL REFERENCES users (id) ON DELETE CASCADE,
    token_hash text NOT NULL UNIQUE,
    expires_at timestamptz NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE cases (
    id uuid PRIMARY KEY,
    name text NOT NULL UNIQUE
        CHECK (char_length(name) BETWEEN 1 AND 100)
        CHECK (name !~ '[\\/:*?"<>|]'),
    received_date date NOT NULL,
    due_date date NOT NULL,
    status text NOT NULL DEFAULT '未実行'
        CHECK (status IN ('未実行', '実行中', '確認中', '失敗', '確定済み')),
    current_run_id text NULL,
    needs_rerun boolean NOT NULL DEFAULT false,
    version integer NOT NULL DEFAULT 1 CHECK (version >= 1),
    created_by uuid NOT NULL REFERENCES users (id) ON DELETE RESTRICT,
    created_at timestamptz NOT NULL DEFAULT now(),
    first_confirmed_at timestamptz NULL,
    updated_at timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE documents (
    id uuid PRIMARY KEY,
    case_id uuid NOT NULL REFERENCES cases (id) ON DELETE CASCADE,
    parent_document_id uuid NULL REFERENCES documents (id) ON DELETE CASCADE,
    file_name text NOT NULL CHECK (char_length(file_name) BETWEEN 1 AND 255),
    kind text NOT NULL CHECK (kind IN ('xlsx', 'pdf', 'eml', 'attachment_unsupported')),
    size_bytes bigint NOT NULL CHECK (size_bytes > 0),
    sha256 text NOT NULL CHECK (sha256 ~ '^[0-9a-f]{64}$'),
    storage_path text NOT NULL UNIQUE,
    page_count integer NULL CHECK (page_count > 0),
    uploaded_by uuid NULL REFERENCES users (id) ON DELETE RESTRICT,
    created_at timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT ck_documents_upload_size
        CHECK (parent_document_id IS NOT NULL OR size_bytes <= 20971520)
);

CREATE TABLE standards (
    id uuid PRIMARY KEY,
    code text NOT NULL UNIQUE,
    created_at timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE standard_dimensions (
    id uuid PRIMARY KEY,
    standard_id uuid NOT NULL REFERENCES standards (id) ON DELETE RESTRICT,
    od_mm numeric(7, 2) NOT NULL CHECK (od_mm > 0),
    wt_mm numeric(6, 2) NOT NULL,
    CONSTRAINT ck_standard_dimensions_wt CHECK (wt_mm > 0 AND wt_mm < od_mm / 2),
    CONSTRAINT uq_standard_dimension UNIQUE (standard_id, od_mm, wt_mm)
);

CREATE TABLE standard_grades (
    id uuid PRIMARY KEY,
    standard_id uuid NOT NULL REFERENCES standards (id) ON DELETE RESTRICT,
    grade text NOT NULL CHECK (char_length(grade) >= 1),
    CONSTRAINT uq_standard_grade UNIQUE (standard_id, grade)
);

CREATE TABLE runs (
    id text PRIMARY KEY CHECK (id ~ '^run_[0-9]{8}_[0-9]{6}_[a-z0-9]{4}$'),
    case_id uuid NOT NULL REFERENCES cases (id) ON DELETE CASCADE,
    status text NOT NULL DEFAULT '実行中'
        CHECK (status IN ('実行中', '成功', '品目なし', '失敗')),
    phase text NOT NULL DEFAULT '読み込み'
        CHECK (phase IN ('読み込み', '抽出', '検証', '自己修正', '完了')),
    docs_done integer NOT NULL DEFAULT 0 CHECK (docs_done >= 0),
    docs_total integer NOT NULL DEFAULT 0 CHECK (docs_total >= 0),
    line_count integer NOT NULL DEFAULT 0 CHECK (line_count BETWEEN 0 AND 200),
    warn_count integer NOT NULL DEFAULT 0 CHECK (warn_count >= 0),
    check_count integer NOT NULL DEFAULT 0 CHECK (check_count >= 0),
    auto_fixed_count integer NOT NULL DEFAULT 0 CHECK (auto_fixed_count >= 0),
    refine_rounds integer NOT NULL DEFAULT 0 CHECK (refine_rounds BETWEEN 0 AND 2),
    tool_calls integer NOT NULL DEFAULT 0 CHECK (tool_calls BETWEEN 0 AND 300),
    tokens_total bigint NOT NULL DEFAULT 0 CHECK (tokens_total >= 0),
    failure_code text NULL CHECK (failure_code IN (
        'LLM_API_ERROR', 'FILE_UNREADABLE', 'ROW_LIMIT', 'CANCELLED', 'TIMEOUT',
        'TOOL_CALL_LIMIT', 'TOKEN_LIMIT', 'BUDGET_LIMIT', 'INTERRUPTED')),
    failure_detail text NULL,
    trace_path text NOT NULL UNIQUE,
    cancel_requested boolean NOT NULL DEFAULT false,
    started_by uuid NOT NULL REFERENCES users (id) ON DELETE RESTRICT,
    started_at timestamptz NOT NULL DEFAULT now(),
    finished_at timestamptz NULL,
    CONSTRAINT ck_runs_failure_code CHECK ((status = '失敗') = (failure_code IS NOT NULL)),
    CONSTRAINT ck_runs_finished_at CHECK ((status = '実行中') = (finished_at IS NULL))
);

ALTER TABLE cases
    ADD CONSTRAINT fk_cases_current_run
    FOREIGN KEY (current_run_id) REFERENCES runs (id) ON DELETE SET NULL;

CREATE TABLE run_documents (
    run_id text NOT NULL REFERENCES runs (id) ON DELETE CASCADE,
    document_id uuid NOT NULL REFERENCES documents (id) ON DELETE CASCADE,
    status text NOT NULL DEFAULT '未読込'
        CHECK (status IN ('未読込', '読込中', '読込済', 'スキップ', '読込失敗')),
    skip_reason text NULL,
    updated_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (run_id, document_id),
    CONSTRAINT ck_run_documents_skip_reason
        CHECK (status <> 'スキップ' OR skip_reason IS NOT NULL)
);

CREATE TABLE item_lines (
    id uuid PRIMARY KEY,
    case_id uuid NOT NULL REFERENCES cases (id) ON DELETE CASCADE,
    run_id text NOT NULL REFERENCES runs (id) ON DELETE CASCADE,
    line_no integer NOT NULL CHECK (line_no >= 1),
    source_document_id uuid NULL REFERENCES documents (id) ON DELETE SET NULL,
    is_manually_added boolean NOT NULL DEFAULT false,
    added_by uuid NULL REFERENCES users (id) ON DELETE RESTRICT,
    added_at timestamptz NULL,
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT uq_line_no UNIQUE (run_id, line_no),
    CONSTRAINT ck_item_lines_manual
        CHECK (NOT is_manually_added OR (added_by IS NOT NULL AND added_at IS NOT NULL))
);

CREATE TABLE line_fields (
    id uuid PRIMARY KEY,
    item_line_id uuid NOT NULL REFERENCES item_lines (id) ON DELETE CASCADE,
    field_name text NOT NULL CHECK (field_name IN (
        'desc', 'std', 'grade', 'od', 'wt', 'len', 'end', 'qty', 'unit', 'deliv', 'rem')),
    value text NULL,
    judgement text NOT NULL DEFAULT 'ok' CHECK (judgement IN ('ok', 'check', 'warn')),
    rule text NULL CHECK (rule IN ('a', 'b', 'c', 'd', 'e', 'f', 'unreadable', 'length_unparsed')),
    reason text NULL,
    inch_original text NULL,
    unreadable boolean NOT NULL DEFAULT false,
    auto_fixed_from text NULL,
    auto_fix_reason text NULL,
    is_manually_edited boolean NOT NULL DEFAULT false,
    confirmed_comment text NULL CHECK (char_length(confirmed_comment) >= 1),
    confirmed_by uuid NULL REFERENCES users (id) ON DELETE RESTRICT,
    confirmed_at timestamptz NULL,
    updated_at timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT uq_line_field UNIQUE (item_line_id, field_name),
    CONSTRAINT ck_line_fields_rule_when_ok CHECK (judgement <> 'ok' OR rule IS NULL),
    CONSTRAINT ck_line_fields_reason CHECK (judgement = 'ok' OR reason IS NOT NULL),
    CONSTRAINT ck_line_fields_auto_fix
        CHECK (auto_fixed_from IS NULL OR auto_fix_reason IS NOT NULL),
    CONSTRAINT ck_line_fields_confirmed CHECK (
        (confirmed_comment IS NULL AND confirmed_by IS NULL AND confirmed_at IS NULL)
        OR (confirmed_comment IS NOT NULL AND confirmed_by IS NOT NULL
            AND confirmed_at IS NOT NULL))
);

CREATE TABLE field_citations (
    id uuid PRIMARY KEY,
    line_field_id uuid NOT NULL REFERENCES line_fields (id) ON DELETE CASCADE,
    document_id uuid NOT NULL REFERENCES documents (id) ON DELETE CASCADE,
    location text NOT NULL CHECK (char_length(location) >= 1),
    page integer NULL CHECK (page >= 1),
    text_snippet text NOT NULL DEFAULT '',
    sort_order integer NOT NULL DEFAULT 0
);

CREATE TABLE field_conflicts (
    id uuid PRIMARY KEY,
    line_field_id uuid NOT NULL REFERENCES line_fields (id) ON DELETE CASCADE,
    candidate_value text NOT NULL,
    document_id uuid NOT NULL REFERENCES documents (id) ON DELETE CASCADE,
    location text NOT NULL,
    page integer NULL CHECK (page >= 1),
    text_snippet text NOT NULL DEFAULT ''
);

CREATE TABLE field_histories (
    id uuid PRIMARY KEY,
    line_field_id uuid NOT NULL REFERENCES line_fields (id) ON DELETE CASCADE,
    user_id uuid NOT NULL REFERENCES users (id) ON DELETE RESTRICT,
    action_type text NOT NULL CHECK (action_type IN ('edit', 'pick_candidate', 'confirm')),
    before_value text NULL,
    after_value text NULL,
    comment text NULL,
    created_at timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT ck_field_histories_comment CHECK (action_type <> 'confirm' OR comment IS NOT NULL)
);

CREATE TABLE case_histories (
    id uuid PRIMARY KEY,
    case_id uuid NOT NULL REFERENCES cases (id) ON DELETE CASCADE,
    user_id uuid NOT NULL REFERENCES users (id) ON DELETE RESTRICT,
    action_type text NOT NULL CHECK (action_type IN (
        'case_created', 'case_updated', 'document_added', 'document_removed', 'line_added',
        'line_deleted', 'confirmed', 'unconfirmed', 'run_started', 'run_cancelled')),
    before_data jsonb NULL,
    after_data jsonb NULL,
    created_at timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE case_versions (
    id uuid PRIMARY KEY,
    case_id uuid NOT NULL REFERENCES cases (id) ON DELETE CASCADE,
    version_no integer NOT NULL CHECK (version_no >= 1),
    snapshot_data jsonb NOT NULL,
    line_count integer NOT NULL CHECK (line_count >= 1),
    confirmed_by uuid NOT NULL REFERENCES users (id) ON DELETE RESTRICT,
    confirmed_at timestamptz NOT NULL DEFAULT now(),
    unconfirmed_by uuid NULL REFERENCES users (id) ON DELETE RESTRICT,
    unconfirmed_at timestamptz NULL,
    unconfirm_reason text NULL CHECK (char_length(unconfirm_reason) >= 1),
    CONSTRAINT uq_case_version UNIQUE (case_id, version_no),
    CONSTRAINT ck_case_versions_unconfirm CHECK (
        (unconfirmed_by IS NULL AND unconfirmed_at IS NULL AND unconfirm_reason IS NULL)
        OR (unconfirmed_by IS NOT NULL AND unconfirmed_at IS NOT NULL
            AND unconfirm_reason IS NOT NULL))
);

CREATE INDEX ix_cases_due_date ON cases (due_date);
CREATE INDEX ix_cases_received_date ON cases (received_date);
CREATE INDEX ix_runs_case_started ON runs (case_id, started_at DESC);
CREATE INDEX ix_runs_running ON runs (status) WHERE status = '実行中';
CREATE INDEX ix_documents_case ON documents (case_id);
CREATE INDEX ix_item_lines_case ON item_lines (case_id);
CREATE INDEX ix_field_citations_field ON field_citations (line_field_id);
CREATE INDEX ix_field_conflicts_field ON field_conflicts (line_field_id);
CREATE INDEX ix_field_histories_field ON field_histories (line_field_id, created_at);
CREATE INDEX ix_case_histories_case ON case_histories (case_id, created_at);
CREATE INDEX ix_sessions_expires ON sessions (expires_at);
"""

STANDARD_CODES = ["API 5L", "ASTM A106", "ASTM A53", "JIS G3454"]


def seed_users() -> list[dict[str, object]]:
    """T-01: 初期パスワードの値は環境ごとの設定から読む（06 §5、08 §4）。"""
    hasher = PasswordHasher()
    rows: list[dict[str, object]] = []
    for n in (1, 2, 3):
        rows.append(
            {
                "id": uuid.uuid4(),
                "login_name": os.environ[f"SEED_USER_{n}_LOGIN"],
                "display_name": os.environ[f"SEED_USER_{n}_NAME"],
                "password_hash": hasher.hash(os.environ[f"SEED_USER_{n}_PASSWORD"]),
            }
        )
    return rows


def upgrade() -> None:
    for statement in DDL.split(";"):
        if statement.strip():
            op.execute(statement)

    users = sa.table(
        "users",
        sa.column("id", sa.Uuid),
        sa.column("login_name", sa.Text),
        sa.column("display_name", sa.Text),
        sa.column("password_hash", sa.Text),
    )
    op.bulk_insert(users, seed_users())

    standards = sa.table("standards", sa.column("id", sa.Uuid), sa.column("code", sa.Text))
    op.bulk_insert(standards, [{"id": uuid.uuid4(), "code": code} for code in STANDARD_CODES])


def downgrade() -> None:
    op.execute("ALTER TABLE cases DROP CONSTRAINT fk_cases_current_run")
    for name in reversed(TABLES):
        op.execute(sa.text(f"DROP TABLE {name}"))

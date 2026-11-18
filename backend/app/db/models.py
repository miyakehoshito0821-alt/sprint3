"""T-01〜T-16 の SQLAlchemy の写像（06-data-model.md §3）。

制約の正はマイグレーション（alembic/versions）。ここは列の名前・型・NULL の可否・外部キーを写す。
tests/integration/test_models_match_schema.py がマイグレーション後の実体との一致を確かめる。
"""

import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import BigInteger, DateTime, ForeignKey, Numeric, Text, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    type_annotation_map = {str: Text(), datetime: DateTime(timezone=True)}


def created() -> Mapped[datetime]:
    return mapped_column(server_default=func.now())


class User(Base):  # T-01
    __tablename__ = "users"
    id: Mapped[uuid.UUID] = mapped_column(primary_key=True)
    login_name: Mapped[str]
    display_name: Mapped[str]
    password_hash: Mapped[str]
    created_at: Mapped[datetime] = created()


class Session(Base):  # T-02
    __tablename__ = "sessions"
    id: Mapped[uuid.UUID] = mapped_column(primary_key=True)
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    token_hash: Mapped[str]
    expires_at: Mapped[datetime]
    created_at: Mapped[datetime] = created()


class Case(Base):  # T-03
    __tablename__ = "cases"
    id: Mapped[uuid.UUID] = mapped_column(primary_key=True)
    name: Mapped[str]
    received_date: Mapped[date]
    due_date: Mapped[date]
    status: Mapped[str] = mapped_column(server_default="未実行")
    current_run_id: Mapped[str | None] = mapped_column(
        ForeignKey("runs.id", ondelete="SET NULL", use_alter=True)
    )
    needs_rerun: Mapped[bool] = mapped_column(server_default="false")
    version: Mapped[int] = mapped_column(server_default="1")
    created_by: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = created()
    first_confirmed_at: Mapped[datetime | None]
    updated_at: Mapped[datetime] = created()


class Document(Base):  # T-04
    __tablename__ = "documents"
    id: Mapped[uuid.UUID] = mapped_column(primary_key=True)
    case_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("cases.id", ondelete="CASCADE"))
    parent_document_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("documents.id", ondelete="CASCADE")
    )
    file_name: Mapped[str]
    kind: Mapped[str]
    size_bytes: Mapped[int] = mapped_column(BigInteger)
    sha256: Mapped[str]
    storage_path: Mapped[str]
    page_count: Mapped[int | None]
    is_scanned: Mapped[bool] = mapped_column(server_default="false")
    uploaded_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = created()


class Standard(Base):  # T-05
    __tablename__ = "standards"
    id: Mapped[uuid.UUID] = mapped_column(primary_key=True)
    code: Mapped[str]
    created_at: Mapped[datetime] = created()


class StandardDimension(Base):  # T-06
    __tablename__ = "standard_dimensions"
    id: Mapped[uuid.UUID] = mapped_column(primary_key=True)
    standard_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("standards.id"))
    od_mm: Mapped[Decimal] = mapped_column(Numeric(7, 2))
    wt_mm: Mapped[Decimal] = mapped_column(Numeric(6, 2))


class StandardGrade(Base):  # T-16
    __tablename__ = "standard_grades"
    id: Mapped[uuid.UUID] = mapped_column(primary_key=True)
    standard_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("standards.id"))
    grade: Mapped[str]


class Run(Base):  # T-07
    __tablename__ = "runs"
    id: Mapped[str] = mapped_column(primary_key=True)
    case_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("cases.id", ondelete="CASCADE"))
    status: Mapped[str] = mapped_column(server_default="実行中")
    phase: Mapped[str] = mapped_column(server_default="読み込み")
    docs_done: Mapped[int] = mapped_column(server_default="0")
    docs_total: Mapped[int] = mapped_column(server_default="0")
    line_count: Mapped[int] = mapped_column(server_default="0")
    warn_count: Mapped[int] = mapped_column(server_default="0")
    check_count: Mapped[int] = mapped_column(server_default="0")
    auto_fixed_count: Mapped[int] = mapped_column(server_default="0")
    refine_rounds: Mapped[int] = mapped_column(server_default="0")
    tool_calls: Mapped[int] = mapped_column(server_default="0")
    tokens_total: Mapped[int] = mapped_column(BigInteger, server_default="0")
    failure_code: Mapped[str | None]
    failure_detail: Mapped[str | None]
    trace_path: Mapped[str]
    cancel_requested: Mapped[bool] = mapped_column(server_default="false")
    started_by: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"))
    started_at: Mapped[datetime] = created()
    finished_at: Mapped[datetime | None]


class RunDocument(Base):  # T-08
    __tablename__ = "run_documents"
    run_id: Mapped[str] = mapped_column(ForeignKey("runs.id", ondelete="CASCADE"), primary_key=True)
    document_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("documents.id", ondelete="CASCADE"), primary_key=True
    )
    status: Mapped[str] = mapped_column(server_default="未読込")
    skip_reason: Mapped[str | None]
    updated_at: Mapped[datetime] = created()


class ItemLine(Base):  # T-09
    __tablename__ = "item_lines"
    id: Mapped[uuid.UUID] = mapped_column(primary_key=True)
    case_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("cases.id", ondelete="CASCADE"))
    run_id: Mapped[str] = mapped_column(ForeignKey("runs.id", ondelete="CASCADE"))
    line_no: Mapped[int]
    source_document_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("documents.id", ondelete="SET NULL")
    )
    is_manually_added: Mapped[bool] = mapped_column(server_default="false")
    added_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))
    added_at: Mapped[datetime | None]
    created_at: Mapped[datetime] = created()
    updated_at: Mapped[datetime] = created()


class LineField(Base):  # T-10
    __tablename__ = "line_fields"
    id: Mapped[uuid.UUID] = mapped_column(primary_key=True)
    item_line_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("item_lines.id", ondelete="CASCADE"))
    field_name: Mapped[str]
    value: Mapped[str | None]
    judgement: Mapped[str] = mapped_column(server_default="ok")
    rule: Mapped[str | None]
    reason: Mapped[str | None]
    inch_original: Mapped[str | None]
    unreadable: Mapped[bool] = mapped_column(server_default="false")
    auto_fixed_from: Mapped[str | None]
    auto_fix_reason: Mapped[str | None]
    is_manually_edited: Mapped[bool] = mapped_column(server_default="false")
    confirmed_comment: Mapped[str | None]
    confirmed_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))
    confirmed_at: Mapped[datetime | None]
    updated_at: Mapped[datetime] = created()


class FieldCitation(Base):  # T-11
    __tablename__ = "field_citations"
    id: Mapped[uuid.UUID] = mapped_column(primary_key=True)
    line_field_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("line_fields.id", ondelete="CASCADE")
    )
    document_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("documents.id", ondelete="CASCADE"))
    location: Mapped[str]
    page: Mapped[int | None]
    text_snippet: Mapped[str] = mapped_column(server_default="")
    sort_order: Mapped[int] = mapped_column(server_default="0")


class FieldConflict(Base):  # T-12
    __tablename__ = "field_conflicts"
    id: Mapped[uuid.UUID] = mapped_column(primary_key=True)
    line_field_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("line_fields.id", ondelete="CASCADE")
    )
    candidate_value: Mapped[str]
    document_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("documents.id", ondelete="CASCADE"))
    location: Mapped[str]
    page: Mapped[int | None]
    text_snippet: Mapped[str] = mapped_column(server_default="")


class FieldHistory(Base):  # T-13
    __tablename__ = "field_histories"
    id: Mapped[uuid.UUID] = mapped_column(primary_key=True)
    line_field_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("line_fields.id", ondelete="CASCADE")
    )
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"))
    action_type: Mapped[str]
    before_value: Mapped[str | None]
    after_value: Mapped[str | None]
    comment: Mapped[str | None]
    created_at: Mapped[datetime] = created()


class CaseHistory(Base):  # T-14
    __tablename__ = "case_histories"
    id: Mapped[uuid.UUID] = mapped_column(primary_key=True)
    case_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("cases.id", ondelete="CASCADE"))
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"))
    action_type: Mapped[str]
    before_data: Mapped[Any | None] = mapped_column(JSONB)
    after_data: Mapped[Any | None] = mapped_column(JSONB)
    created_at: Mapped[datetime] = created()


class CaseVersion(Base):  # T-15
    __tablename__ = "case_versions"
    id: Mapped[uuid.UUID] = mapped_column(primary_key=True)
    case_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("cases.id", ondelete="CASCADE"))
    version_no: Mapped[int]
    snapshot_data: Mapped[Any] = mapped_column(JSONB)
    line_count: Mapped[int]
    confirmed_by: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"))
    confirmed_at: Mapped[datetime] = created()
    unconfirmed_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))
    unconfirmed_at: Mapped[datetime | None]
    unconfirm_reason: Mapped[str | None]


class CorrectionExample(Base):  # T-17
    __tablename__ = "correction_examples"
    id: Mapped[uuid.UUID] = mapped_column(primary_key=True)
    case_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("cases.id", ondelete="CASCADE"))
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"))
    field_name: Mapped[str]
    before_value: Mapped[str | None]
    after_value: Mapped[str | None]
    reason: Mapped[str | None]
    standard: Mapped[str | None]
    document_kind: Mapped[str | None]
    created_at: Mapped[datetime] = created()


class CaseCustomer(Base):  # T-18
    __tablename__ = "case_customers"
    id: Mapped[uuid.UUID] = mapped_column(primary_key=True)
    case_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("cases.id", ondelete="CASCADE"))
    position: Mapped[int]
    name: Mapped[str]

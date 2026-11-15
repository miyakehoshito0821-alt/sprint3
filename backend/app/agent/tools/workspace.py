"""その実行の作業領域（run_id に属する T-09〜T-12）と、検証の行の行き来。

検証の行は app/domain/validation.py の LineState。
"""

import uuid
from collections import defaultdict

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.db.models import Document, FieldCitation, FieldConflict, ItemLine, LineField
from app.domain.validation import FIELDS, FieldState, LineState, Source, candidate_order


def load_lines(session: Session, run_id: str, fill_missing: bool = True) -> list[LineState]:
    """作業領域の品目行を No の順に読む。fill_missing なら、欠けた項目を空欄で補う。"""
    lines = list(
        session.scalars(
            select(ItemLine).where(ItemLine.run_id == run_id).order_by(ItemLine.line_no)
        )
    )
    if not lines:
        return []
    fields = list(
        session.scalars(
            select(LineField).where(LineField.item_line_id.in_([ln.id for ln in lines]))
        )
    )
    field_ids = [f.id for f in fields]
    documents = session.execute(
        select(Document.id, Document.file_name).where(Document.case_id == lines[0].case_id)
    ).all()
    names = {document_id: file_name for document_id, file_name in documents}
    citations: dict[uuid.UUID, list[Source]] = defaultdict(list)
    for c in session.scalars(
        select(FieldCitation)
        .where(FieldCitation.line_field_id.in_(field_ids))
        .order_by(FieldCitation.sort_order, FieldCitation.id)
    ):
        citations[c.line_field_id].append(
            Source(str(c.document_id), names[c.document_id], c.location, c.page, c.text_snippet)
        )
    conflicts: dict[uuid.UUID, list[tuple[str, Source]]] = defaultdict(list)
    for k in session.scalars(
        select(FieldConflict).where(FieldConflict.line_field_id.in_(field_ids))
    ):
        source = Source(
            str(k.document_id), names[k.document_id], k.location, k.page, k.text_snippet
        )
        conflicts[k.line_field_id].append((k.candidate_value, source))
    for candidates in conflicts.values():
        candidates.sort(key=candidate_order)
    by_line: dict[uuid.UUID, dict[str, FieldState]] = defaultdict(dict)
    for f in fields:
        by_line[f.item_line_id][f.field_name] = FieldState(
            value=f.value,
            sources=citations[f.id],
            unreadable=f.unreadable,
            manually_edited=f.is_manually_edited,
            confirmed=f.confirmed_at is not None,
            candidates=conflicts[f.id],
            judgement=f.judgement,
            rule=f.rule,
            reason=f.reason,
        )
    result = []
    for line in lines:
        states = by_line[line.id]
        if fill_missing:
            states = {name: states.get(name) or FieldState(value=None) for name in FIELDS}
        result.append(
            LineState(
                id=str(line.id),
                line_no=line.line_no,
                source_document_id=str(line.source_document_id)
                if line.source_document_id
                else None,
                fields=states,
                is_manually_added=line.is_manually_added,
            )
        )
    return result


def _write_sources(session: Session, field_id: uuid.UUID, sources: list[Source]) -> None:
    session.execute(delete(FieldCitation).where(FieldCitation.line_field_id == field_id))
    for order, source in enumerate(sources):
        session.add(
            FieldCitation(
                id=uuid.uuid4(),
                line_field_id=field_id,
                document_id=uuid.UUID(source.document_id),
                location=source.location,
                page=source.page,
                text_snippet=source.text,
                sort_order=order,
            )
        )


def save_judged(session: Session, run_id: str, judged: list[LineState]) -> None:
    """検証の結果を作業領域に書き戻す。まとめた行の残りを消し、No を詰め、判定・候補を書く。"""
    absorbed = [uuid.UUID(i) for line in judged for i in line.absorbed_ids]
    if absorbed:
        session.execute(delete(ItemLine).where(ItemLine.id.in_(absorbed)))
        session.flush()
    rows = {ln.id: ln for ln in session.scalars(select(ItemLine).where(ItemLine.run_id == run_id))}
    for line in judged:  # No は小さくなる方へしか動かないので、前から 1 行ずつ振り直す
        row = rows[uuid.UUID(line.id)]
        row.line_no = line.line_no
        row.source_document_id = (
            uuid.UUID(line.source_document_id) if line.source_document_id else None
        )
        session.flush()
    stored = {
        (f.item_line_id, f.field_name): f
        for f in session.scalars(
            select(LineField).where(LineField.item_line_id.in_([uuid.UUID(ln.id) for ln in judged]))
        )
    }
    for line in judged:
        line_id = uuid.UUID(line.id)
        for name, state in line.fields.items():
            field = stored.get((line_id, name))
            if field is None:
                field = LineField(id=uuid.uuid4(), item_line_id=line_id, field_name=name)
                session.add(field)
            field.value = state.value
            field.unreadable = state.unreadable
            field.judgement, field.rule, field.reason = state.judgement, state.rule, state.reason
            session.flush()
            if line.absorbed_ids:  # この検証でまとめた行は、引用元と候補を書き直す
                _write_sources(session, field.id, state.sources)
                session.execute(
                    delete(FieldConflict).where(FieldConflict.line_field_id == field.id)
                )
                for value, source in state.candidates:
                    session.add(
                        FieldConflict(
                            id=uuid.uuid4(),
                            line_field_id=field.id,
                            candidate_value=value,
                            document_id=uuid.UUID(source.document_id),
                            location=source.location,
                            page=source.page,
                            text_snippet=source.text,
                        )
                    )
    session.flush()

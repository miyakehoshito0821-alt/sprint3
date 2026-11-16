"use client";

// S-04.E-10〜E-13 品目の表（04-screens.md S-04、モック #S-04）
import { memo } from "react";

import { cn } from "@/lib/utils";
import {
  FIELD_LABELS,
  FIELD_NAMES,
  type FieldCell,
  type FieldName,
  type ItemLine,
} from "@/lib/api/items";

export type Selection = { itemId: string; field: FieldName };

const NUMERIC: FieldName[] = ["od", "wt", "qty"]; // 右寄せ・等幅

export function cellClass(cell: FieldCell): string {
  if (cell.confirmed) return "cell-done";
  return { ok: "cell-ok", check: "cell-check", warn: "cell-warn" }[cell.judgement];
}

export function ItemTable({
  lines,
  selection,
  onSelect,
  onEdit,
  onDelete,
}: {
  lines: ItemLine[];
  selection: Selection | null;
  onSelect: (selection: Selection) => void;
  /** セルのダブルクリックで E-30 にフォーカス */
  onEdit?: (selection: Selection) => void;
  /** E-15。確定済みでは渡さない */
  onDelete?: (line: ItemLine) => void;
}) {
  return (
    <table
      className="text-sm border-separate border-spacing-0 w-max min-w-full"
      data-id="S-04.E-10"
    >
      <thead className="sticky top-0 z-10">
        <tr>
          <th className="cell bg-muted text-muted-foreground font-medium cursor-default sticky left-0 z-10">
            No
          </th>
          {FIELD_NAMES.map((name) => (
            <th
              key={name}
              className="cell bg-muted text-left text-muted-foreground font-medium cursor-default"
            >
              {FIELD_LABELS[name]}
            </th>
          ))}
          <th className="cell bg-muted text-left text-muted-foreground font-medium cursor-default">
            引用元
          </th>
          <th className="cell bg-muted cursor-default" />
        </tr>
      </thead>
      <tbody>
        {lines.map((line) => (
          <ItemRow
            key={line.item_id}
            line={line}
            selectedField={selection?.itemId === line.item_id ? selection.field : null}
            onSelect={onSelect}
            onEdit={onEdit}
            onDelete={onDelete}
          />
        ))}
      </tbody>
    </table>
  );
}

type RowProps = {
  line: ItemLine;
  selectedField: FieldName | null;
  onSelect: (selection: Selection) => void;
  onEdit?: (selection: Selection) => void;
  onDelete?: (line: ItemLine) => void;
};

/**
 * 1 行。行のデータと選択が変わったときだけ描き直す（200 行で反映を 1 秒以内に。N-02）。
 * 渡す関数は、呼ばれたときに最新の状態を読む（review.tsx）ので、比べない。
 */
const ItemRow = memo(
  function ItemRow({ line, selectedField, onSelect, onEdit, onDelete }: RowProps) {
    return (
      <tr>
        <td className="cell num text-muted-foreground cursor-default sticky left-0 bg-card">
          {line.line_no}
        </td>
        {line.fields.map((cell) => {
          const selected = selectedField === cell.field_name;
          return (
            <td
              key={cell.field_name}
              className={cn(
                "cell",
                cellClass(cell),
                selected && "cell-selected",
                NUMERIC.includes(cell.field_name) && "num text-right",
              )}
              data-id="S-04.E-11"
              aria-selected={selected}
              onClick={() => onSelect({ itemId: line.item_id, field: cell.field_name })}
              onDoubleClick={() => onEdit?.({ itemId: line.item_id, field: cell.field_name })}
            >
              {cell.value === null || cell.value === "" ? (
                <span className="text-muted-foreground">—</span>
              ) : (
                cell.value
              )}
              {cell.auto_fixed ? (
                <span className="mark-auto" data-id="S-04.E-12">
                  自動
                </span>
              ) : null}
              {cell.manually_edited ? (
                <span className="mark-manual" data-id="S-04.E-13">
                  手
                </span>
              ) : null}
            </td>
          );
        })}
        <td
          className="cell text-xs text-muted-foreground"
          onClick={() => onSelect({ itemId: line.item_id, field: "desc" })}
        >
          {line.source_label}
        </td>
        <td className="cell cursor-default">
          {onDelete ? (
            <button
              type="button"
              className="text-xs text-muted-foreground hover:text-destructive"
              data-id="S-04.E-15"
              onClick={() => onDelete(line)}
            >
              削除
            </button>
          ) : null}
        </td>
      </tr>
    );
  },
  (before, after) =>
    before.line === after.line &&
    before.selectedField === after.selectedField &&
    Boolean(before.onEdit) === Boolean(after.onEdit) &&
    Boolean(before.onDelete) === Boolean(after.onDelete),
);

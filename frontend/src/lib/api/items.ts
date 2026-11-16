// API-14〜API-16（07-api-ipo.md）
import type { CaseWithRerun } from "./cases";
import { apiFetch } from "./client";

export const FIELD_NAMES = [
  "desc",
  "std",
  "grade",
  "od",
  "wt",
  "len",
  "end",
  "qty",
  "unit",
  "deliv",
  "rem",
] as const;
export type FieldName = (typeof FIELD_NAMES)[number];

/** S-04.E-10 の列名（モック #S-04 の COLS と同じ） */
export const FIELD_LABELS: Record<FieldName, string> = {
  desc: "品名",
  std: "規格",
  grade: "グレード",
  od: "外径 (mm)",
  wt: "肉厚 (mm)",
  len: "長さ",
  end: "端部",
  qty: "数量",
  unit: "単位",
  deliv: "納期",
  rem: "備考",
};

export type Judgement = "ok" | "check" | "warn";

export type FieldCell = {
  item_id: string;
  field_name: FieldName;
  value: string | null;
  judgement: Judgement;
  confirmed: boolean;
  reason: string | null;
  auto_fixed: boolean;
  manually_edited: boolean;
  inch_original: string | null;
};

export type Counters = { warn: number; check: number };

export type ItemLine = {
  item_id: string;
  line_no: number;
  is_manually_added: boolean;
  source_label: string;
  fields: FieldCell[];
};

export type Items = {
  case: CaseWithRerun;
  lines: ItemLine[];
  unresolved_count: Counters;
  latest_version: { version_no: number; confirmed_at: string; confirmed_by_name: string } | null;
  last_run_finished_at: string | null;
};

export type Citation = {
  document_id: string;
  file_name: string;
  kind: "pdf" | "xlsx" | "eml" | string;
  location: string;
  page: number | null;
  text_snippet: string;
};

export type FieldDetail = {
  field: FieldCell & {
    auto_fixed_from: string | null;
    auto_fix_reason: string | null;
    confirmed_comment: string | null;
    confirmed_by_name: string | null;
    confirmed_at: string | null;
  };
  citations: Citation[];
  conflicts: (Omit<Citation, "kind"> & { candidate_id: string; candidate_value: string })[];
  histories: {
    action_type: "edit" | "pick_candidate" | "confirm";
    before_value: string | null;
    after_value: string | null;
    comment: string | null;
    user_name: string;
    created_at: string;
  }[];
};

export function getItems(caseId: string): Promise<Items> {
  return apiFetch(`/cases/${caseId}/items`);
}

export function getFieldDetail(
  caseId: string,
  itemId: string,
  field: FieldName,
): Promise<FieldDetail> {
  return apiFetch(`/cases/${caseId}/items/${itemId}/fields/${field}/detail`);
}

/** API-16 の画像の URL（<img> がそのまま取りに行く） */
export function pageImageUrl(documentId: string, page: number): string {
  return `/api/v1/documents/${documentId}/pages/${page}.png`;
}

/** 未解消（確認済みでない要確認・警告。R-06-4） */
export function isOpen(cell: FieldCell): boolean {
  return !cell.confirmed && (cell.judgement === "warn" || cell.judgement === "check");
}

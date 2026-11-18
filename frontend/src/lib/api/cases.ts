// API-04, API-05, API-07, API-09（07-api-ipo.md）
import { apiFetch, jsonBody } from "./client";

export type CaseStatus = "未実行" | "実行中" | "確認中" | "失敗" | "確定済み";

export type CaseSummary = {
  id: string;
  name: string;
  received_date: string;
  due_date: string;
  status: CaseStatus;
  no_items: boolean;
  latest_version_no: number | null;
  elapsed_minutes: number;
  deadline_badge: "期限内" | "期限超過" | null;
  version: number;
};

export type CaseWithRerun = CaseSummary & { needs_rerun: boolean };

export type DocumentView = {
  id: string;
  file_name: string;
  kind: "xlsx" | "pdf" | "eml" | "attachment_unsupported";
  parent_document_id: string | null;
  size_bytes: number;
  page_count: number | null;
  is_scanned: boolean;
  read_status: "未読込" | "読込中" | "読込済" | "スキップ" | "読込失敗";
  skip_reason: string | null;
};

export function listCases(): Promise<{ cases: CaseSummary[]; has_running: boolean }> {
  return apiFetch("/cases");
}

export function createCase(
  name: string,
  receivedDate: string,
  customerNames: string[] = [],
): Promise<{ case: CaseSummary }> {
  return apiFetch("/cases", {
    method: "POST",
    ...jsonBody({ name, received_date: receivedDate, customer_names: customerNames }),
  });
}

export function uploadDocuments(
  caseId: string,
  version: number,
  files: File[],
): Promise<{ documents: DocumentView[]; case: CaseWithRerun }> {
  const form = new FormData();
  form.append("version", String(version));
  for (const file of files) form.append("files", file);
  return apiFetch(`/cases/${caseId}/documents`, { method: "POST", body: form });
}

export function deleteCase(caseId: string): Promise<void> {
  return apiFetch(`/cases/${caseId}`, { method: "DELETE" });
}

// API-06, API-08, API-10（07-api-ipo.md）
import type { CaseSummary, CaseWithRerun, DocumentView } from "./cases";
import { apiFetch, jsonBody } from "./client";

export type FailureCode =
  | "LLM_API_ERROR"
  | "FILE_UNREADABLE"
  | "ROW_LIMIT"
  | "CANCELLED"
  | "TIMEOUT"
  | "TOOL_CALL_LIMIT"
  | "TOKEN_LIMIT"
  | "BUDGET_LIMIT"
  | "INTERRUPTED";

export type RunDetail = {
  id: string;
  status: "実行中" | "成功" | "品目なし" | "失敗";
  phase: "読み込み" | "抽出" | "検証" | "自己修正" | "完了";
  docs_done: number;
  docs_total: number;
  line_count: number;
  warn_count: number;
  check_count: number;
  auto_fixed_count: number;
  refine_rounds: number;
  failure_code: FailureCode | null;
  failure_detail: string | null;
  started_at: string;
  finished_at: string | null;
};

export type RunHistory = Pick<
  RunDetail,
  "id" | "status" | "phase" | "started_at" | "finished_at" | "failure_code" | "failure_detail"
>;

export type VersionHistory = {
  version_no: number;
  confirmed_at: string;
  confirmed_by_name: string;
  unconfirmed_at: string | null;
  unconfirmed_by_name: string | null;
  unconfirm_reason: string | null;
};

export type CaseDetail = {
  case: CaseWithRerun;
  documents: DocumentView[];
  current_run: RunDetail | null;
  runs: RunHistory[];
  customer_names: string[];
  versions: VersionHistory[];
};

export function getCaseDetail(caseId: string): Promise<CaseDetail> {
  return apiFetch(`/cases/${caseId}`);
}

export function updateCase(
  caseId: string,
  version: number,
  name: string,
  receivedDate: string,
  customerNames: string[],
): Promise<{ case: CaseSummary }> {
  return apiFetch(`/cases/${caseId}`, {
    method: "PATCH",
    ...jsonBody({ version, name, received_date: receivedDate, customer_names: customerNames }),
  });
}

export function removeDocument(
  caseId: string,
  documentId: string,
  version: number,
): Promise<{ case: CaseWithRerun }> {
  return apiFetch(`/cases/${caseId}/documents/${documentId}?version=${version}`, {
    method: "DELETE",
  });
}

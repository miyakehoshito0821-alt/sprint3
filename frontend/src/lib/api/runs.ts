// API-11 実行の開始、API-12 実行の状態、API-13 実行の中止（07-api-ipo.md）
import type { CaseStatus, CaseSummary, CaseWithRerun } from "./cases";
import type { RunDetail } from "./case-detail";
import { apiFetch, jsonBody } from "./client";

export function startRun(
  caseId: string,
  version: number,
  discardEdits: boolean,
): Promise<{ run_id: string; case: CaseWithRerun }> {
  return apiFetch(`/cases/${caseId}/runs`, {
    method: "POST",
    ...jsonBody({ version, discard_edits: discardEdits }),
  });
}

export function getExecutionStatus(
  caseId: string,
): Promise<{ case_status: CaseStatus; run: RunDetail | null; version: number }> {
  return apiFetch(`/cases/${caseId}/execution-status`);
}

export function cancelRun(caseId: string): Promise<{ case: CaseSummary; run: RunDetail }> {
  return apiFetch(`/cases/${caseId}/runs/current/cancel`, { method: "POST" });
}

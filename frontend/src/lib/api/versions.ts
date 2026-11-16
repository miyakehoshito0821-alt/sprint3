// API-21 確定、API-22 確定解除、API-23 確定版 Excel（07-api-ipo.md）
import type { CaseSummary } from "./cases";
import { ApiError, apiFetch, jsonBody, type ApiErrorBody } from "./client";

export function confirmCase(
  caseId: string,
  version: number,
): Promise<{ case: CaseSummary; version_no: number }> {
  return apiFetch(`/cases/${caseId}/confirm`, { method: "POST", ...jsonBody({ version }) });
}

export function unconfirmCase(
  caseId: string,
  version: number,
  reason: string,
): Promise<{ case: CaseSummary }> {
  return apiFetch(`/cases/${caseId}/unconfirm`, {
    method: "POST",
    ...jsonBody({ version, reason }),
  });
}

const EXCEL_FAILED: ApiErrorBody = {
  code: "E-INTERNAL",
  message: "Excel を作れませんでした。もう一度お試しください",
  details: [],
};

/** Content-Disposition の filename*（RFC 5987、UTF-8）からファイル名を取り出す */
export function fileNameOf(disposition: string | null, fallback: string): string {
  const encoded = disposition?.match(/filename\*=UTF-8''([^;]+)/i)?.[1];
  return encoded ? decodeURIComponent(encoded) : fallback;
}

/** API-23。最新の版の .xlsx とファイル名（R-13-2） */
export async function downloadExcel(caseId: string): Promise<{ blob: Blob; fileName: string }> {
  const res = await fetch(`/api/v1/cases/${caseId}/versions/latest/excel`, {
    credentials: "same-origin",
  });
  if (!res.ok) {
    const body = (await res.json().catch(() => null)) as { error?: ApiErrorBody } | null;
    throw new ApiError(res.status, body?.error ?? EXCEL_FAILED);
  }
  return {
    blob: await res.blob(),
    fileName: fileNameOf(res.headers.get("Content-Disposition"), "ItemList.xlsx"),
  };
}

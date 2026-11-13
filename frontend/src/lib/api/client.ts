// 07-api-ipo.md の共通エラー形式をそのまま画面に渡す。ブラウザがつなぐのは同じオリジンの /api/v1 だけ。

export type ApiErrorBody = {
  code: `E-${string}`;
  message: string; // 画面にそのまま出せる日本語（07 冒頭）
  details: { field: string; rule: string; message: string }[];
};

export class ApiError extends Error {
  readonly code: ApiErrorBody["code"];
  readonly details: ApiErrorBody["details"];
  readonly status: number;

  constructor(status: number, body: ApiErrorBody) {
    super(body.message);
    this.status = status;
    this.code = body.code;
    this.details = body.details;
  }
}

const INTERNAL: ApiErrorBody = {
  code: "E-INTERNAL",
  message: "保存できませんでした。もう一度お試しください",
  details: [],
};

export async function apiFetch<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`/api/v1${path}`, { ...init, credentials: "same-origin" });
  if (!res.ok) {
    const body = (await res.json().catch(() => null)) as { error?: ApiErrorBody } | null;
    throw new ApiError(res.status, body?.error ?? INTERNAL);
  }
  return (res.status === 204 ? undefined : await res.json()) as T;
}

export function jsonBody(value: unknown): RequestInit {
  return { headers: { "Content-Type": "application/json" }, body: JSON.stringify(value) };
}

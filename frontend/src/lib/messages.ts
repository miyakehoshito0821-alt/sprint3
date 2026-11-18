// 04-screens.md の文言（そのまま）。画面に出す日本語はここに集める。

export const COMMON = {
  unauthorized: "ログインの有効期間（8 時間）が切れました。もう一度ログインしてください",
  forbidden: "操作を受け付けられませんでした。画面を読み込み直してください",
  notFound: "対象が見つかりません（削除された可能性があります）",
  stale: "他の人が先に変更しました。画面を読み込み直してください",
  runLimit: "同時に実行できるのは 3 案件までです。ほかの案件の実行が終わってから始めてください",
  internal: "保存できませんでした。もう一度お試しください",
} as const;

export const S01 = {
  productName: "引合書整理",
  department: "T社 鋼管室",
  loginFailed: "ユーザー名またはパスワードが違います",
  emptyInput: "ユーザー名とパスワードを入力してください",
  internal: "ログインできませんでした。もう一度お試しください",
  expired: COMMON.unauthorized,
} as const;

// S-03.E-16 失敗の理由（04-screens.md S-03「失敗の理由」）
export const FAILURE_REASONS = {
  LLM_API_ERROR:
    "エージェントの処理でエラーが起きました（LLM API の応答エラー）。時間をおいて再実行してください",
  FILE_UNREADABLE: "ファイルを開けません（{file} が壊れている可能性があります）",
  ROW_LIMIT: "対象行数が上限（200 行）を超えています",
  CANCELLED: "利用者が中止",
  TIMEOUT: "上限到達（実行時間 10 分）",
  TOOL_CALL_LIMIT: "上限到達（ツール呼び出し 300 回）",
  TOKEN_LIMIT: "上限到達（トークン 200 万）",
  BUDGET_LIMIT: "上限到達（費用 $20）",
  INTERRUPTED: "サーバーの再起動で中断しました。もう一度実行してください",
  MASKING_FAILED: "機密情報を伏せられなかったため、実行を止めました。もう一度実行してください",
} as const;

export function failureReason(code: keyof typeof FAILURE_REASONS, detail: string | null): string {
  return FAILURE_REASONS[code].replace("{file}", detail ?? "");
}

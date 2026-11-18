// 顧客名の欄（S-02.E-24、S-03.E-27、R-02-6）: 1 行に 1 社。前後の空白を除き、空の行は捨てる
export function customerLines(text: string): string[] {
  return text
    .split(/\r?\n/)
    .map((line) => line.trim())
    .filter((line) => line !== "");
}

export const CUSTOMER_PLACEHOLDER = "1 行に 1 社（5 社まで）。例: EPC-A 株式会社";
export const CUSTOMER_NOTE = "AI に渡す前に伏せ字にします";

/** API の E-VALIDATION のうち、顧客名の欄のもの（details の field が customer_names） */
export function isCustomerError(details: { field?: string | null }[] | undefined): boolean {
  return (details ?? []).some((detail) => detail.field === "customer_names");
}

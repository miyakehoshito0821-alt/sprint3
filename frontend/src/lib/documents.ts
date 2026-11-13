// 書類の受け付けの規則（R-03-1〜R-03-4）。文言は 04-screens.md S-03.E-10。
export const MAX_FILE_BYTES = 20 * 1024 * 1024;
export const MAX_FILES = 20;
const EXTENSIONS = [".xlsx", ".pdf", ".eml"];

export function checkFiles(files: File[], alreadyUploaded: number): string | null {
  for (const file of files) {
    const name = file.name.toLowerCase();
    if (!EXTENSIONS.some((ext) => name.endsWith(ext))) {
      return `対応していない形式です（.xlsx / .pdf / .eml のみ）: ${file.name}`;
    }
    if (file.size > MAX_FILE_BYTES) {
      return `1 ファイルの上限（20MB）を超えています: ${file.name}`;
    }
  }
  if (alreadyUploaded + files.length > MAX_FILES) {
    return "1 案件の上限（20 ファイル）を超えています";
  }
  return null;
}

/** 受け付ける書類と、受け付けない理由（最初の 1 つ）に分ける（S-03「受け付けた書類だけ E-08 に並ぶ」）。 */
export function partitionFiles(
  files: File[],
  alreadyUploaded: number,
): { accepted: File[]; error: string | null } {
  const accepted: File[] = [];
  let error: string | null = null;
  for (const file of files) {
    const problem = checkFiles([file], 0);
    if (problem) error ??= problem;
    else accepted.push(file);
  }
  if (alreadyUploaded + accepted.length > MAX_FILES) {
    return { accepted: [], error: "1 案件の上限（20 ファイル）を超えています" };
  }
  return { accepted, error };
}

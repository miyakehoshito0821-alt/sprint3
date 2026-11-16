// E2E の共通の手順。ログインの情報はリポジトリの根の .env（初期データの利用者 1）から読む。
import { readFileSync } from "node:fs";
import { resolve } from "node:path";

import { expect, type Page } from "@playwright/test";

const ROOT = resolve(__dirname, "..", "..");
export const SAMPLES = resolve(ROOT, "backend/tests/fixtures/samples");
export const SPECIAL = resolve(ROOT, "backend/tests/fixtures/special");

function seedUser(): { login: string; password: string } {
  const env = Object.fromEntries(
    readFileSync(resolve(ROOT, ".env"), "utf8")
      .split("\n")
      .filter((line) => line.includes("=") && !line.startsWith("#"))
      .map((line) => [line.slice(0, line.indexOf("=")), line.slice(line.indexOf("=") + 1)]),
  );
  return { login: env.SEED_USER_1_LOGIN, password: env.SEED_USER_1_PASSWORD };
}

export async function login(page: Page) {
  const { login, password } = seedUser();
  await page.goto("/login");
  await page.fill('[data-id="S-01.E-01"]', login);
  await page.fill('input[type="password"]', password);
  await page.keyboard.press("Enter");
  await page.waitForURL("**/cases");
}

/** S-02 の新規案件ダイアログで、書類を同時に上げて登録する。S-03 に移る */
export async function createCase(page: Page, name: string, received: string, files: string[]) {
  await page.getByText("＋ 新規案件").click();
  await page.fill('[data-id="S-02.E-12"]', name);
  await page.fill('[data-id="S-02.E-13"]', received);
  await page.locator('[data-id="S-02.E-15"] input[type="file"]').setInputFiles(files);
  await page.click('[data-id="S-02.E-16"]');
  await page.waitForURL(/\/cases\/[0-9a-f-]{36}$/);
  return page.url().split("/").pop() as string;
}

/** S-03 で実行し、確認へ進む（LLM はスタブなので数秒で終わる） */
export async function runAndReview(page: Page) {
  await page.getByRole("button", { name: "実行する" }).click();
  const proceed = page.locator('[data-id="S-03.E-18"]');
  await expect(proceed).toBeVisible({ timeout: 90_000 });
  await proceed.click();
  await page.waitForURL("**/review");
  await expect(page.locator('[data-id="S-04.E-10"]')).toBeVisible();
}

export function todayIso(): string {
  return new Intl.DateTimeFormat("sv-SE", { timeZone: "Asia/Tokyo" }).format(new Date());
}

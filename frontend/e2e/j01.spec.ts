// TC-144: J-01 の端から端まで（LLM はサンプル 5 の結果を返すスタブ。ADR-010）。TC-109 は Chromium で流す
import { expect, test } from "@playwright/test";

import { SAMPLES, createCase, login, runAndReview, todayIso } from "./helpers";

test("TC-144 ログインから集計まで、J-01 を端から端まで通る", async ({ page }) => {
  const received = todayIso();
  const month = received.slice(0, 7);
  await login(page);

  // S-05 の今月の行（前の値）
  await page.goto("/reports/monthly");
  await expect(page.locator('[data-id="S-05.E-01"], [data-id="S-05.E-03"]')).toBeVisible();
  const monthRow = page.getByRole("row").filter({ hasText: month });
  const before = (await monthRow.count())
    ? (await monthRow.getByRole("cell").allTextContents()).map((t) => t.trim())
    : [month, "0", "0"];

  // S-02 新規案件（書類を同時に上げる）→ S-03 実行 → 確認へ進む
  await page.goto("/cases");
  const name = `E2E 案件 ${Date.now()}`;
  await createCase(page, name, received, [
    `${SAMPLES}/05/ItemList_P-Refinery.xlsx`,
    `${SAMPLES}/05/TechSpec_P-Refinery.pdf`,
  ]);
  await runAndReview(page);

  // S-04: 次の未解消へを順に、値を直す・候補を選ぶ・確認済みにする
  const remain = page.locator('[data-id="S-04.E-03"] .remain-num');
  const done = { edit: 0, pick: 0, confirm: 0 };
  for (let i = 0; i < 20 && (await remain.textContent())?.trim() !== "0"; i++) {
    await page.getByRole("button", { name: "次の未解消へ ↓" }).click();
    await expect(page.locator('[data-id="S-04.E-17"]')).toBeVisible();
    const heading =
      (await page.locator('[data-id="S-04.E-16"] .text-xs').first().textContent()) ?? "";
    const before = await remain.textContent();
    const candidates = page.locator('[data-id="S-04.E-20"] button');
    if (await candidates.count()) {
      await candidates.first().click();
      done.pick += 1;
    } else if (heading.includes("納期")) {
      await page.fill("#side-val", "2027-04-10");
      await page.getByRole("button", { name: "反映" }).click();
      done.edit += 1;
    } else {
      await page.fill('[data-id="S-04.E-21"] textarea', "顧客に確認済み（E2E）");
      await page.getByRole("button", { name: "確認済みにする" }).click();
      done.confirm += 1;
    }
    await expect(remain).not.toHaveText(before ?? "");
  }
  await expect(remain).toHaveText("0");
  expect(done.edit).toBeGreaterThan(0);
  expect(done.pick).toBeGreaterThan(0);
  expect(done.confirm).toBeGreaterThan(0);

  // 確定 → Excel をダウンロード
  await page.click('[data-id="S-04.E-08"]');
  await page.locator('[data-id="S-04.E-23"] button', { hasText: "確定する" }).click();
  await expect(page.locator('[data-id="S-04.E-27"]')).toBeVisible();
  await expect(page.getByText("v1 として確定しました")).toBeVisible();
  const [download] = await Promise.all([
    page.waitForEvent("download"),
    page.click('[data-id="S-04.E-24"]'),
  ]);
  expect(download.suggestedFilename()).toBe(`${name}_ItemList_v1.xlsx`);

  // S-02 で期限内
  await page.goto("/cases");
  const row = page.getByRole("row").filter({ hasText: name });
  await expect(row).toContainText("期限内");
  await expect(row).toContainText("確定済み");

  // S-05 で集計に 1 件（件数と確定が 1 ずつ増える）
  await page.goto("/reports/monthly");
  await expect(monthRow).toBeVisible();
  const after = (await monthRow.getByRole("cell").allTextContents()).map((t) => t.trim());
  expect(Number(after[1])).toBe(Number(before[1]) + 1);
  expect(Number(after[2])).toBe(Number(before[2]) + 1);
});

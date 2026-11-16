// TC-098（N-02）: 200 行の案件で、S-02 の表示・S-04 のセルの反映・引用元の表示がそれぞれ 1 秒以内
import { expect, test } from "@playwright/test";

import { SPECIAL, createCase, login, runAndReview, todayIso } from "./helpers";

const LIMIT_MS = 1000;

test("TC-098 200 行の案件で 3 つの操作がそれぞれ 1 秒以内", async ({ page }) => {
  await login(page);
  const name = `E2E 200 行 ${Date.now()}`;
  await createCase(page, name, todayIso(), [`${SPECIAL}/rows_200.xlsx`]);
  await runAndReview(page);
  await expect(page.locator('[data-id="S-04.E-10"] tbody tr')).toHaveCount(200);

  // S-04: 引用元の表示（セルを選んでから引用元が出るまで）
  let started = Date.now();
  await page.locator('[data-id="S-04.E-10"] tbody tr').nth(150).locator("td").nth(1).click();
  await expect(page.locator('[data-id="S-04.E-17"]')).toBeVisible();
  const citation = Date.now() - started;

  // S-04: セルの反映（反映を押してから表に出るまで）
  await page.fill("#side-val", "Line Pipe E2E");
  started = Date.now();
  await page.getByRole("button", { name: "反映" }).click();
  await expect(
    page.locator('[data-id="S-04.E-10"] tbody tr').nth(150).locator("td").nth(1),
  ).toContainText("Line Pipe E2E");
  const apply = Date.now() - started;

  // S-02 の表示（移動してから案件の行が出るまで）
  started = Date.now();
  await page.goto("/cases");
  await expect(page.getByRole("row").filter({ hasText: name })).toBeVisible();
  const list = Date.now() - started;

  console.log(`TC-098: 引用元 ${citation}ms、反映 ${apply}ms、S-02 ${list}ms`);
  expect(citation).toBeLessThan(LIMIT_MS);
  expect(apply).toBeLessThan(LIMIT_MS);
  expect(list).toBeLessThan(LIMIT_MS);
});

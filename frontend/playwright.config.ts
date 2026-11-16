// E2E（09-verification.md TC-144, TC-098, TC-109、ADR-010）。
// E2E 用のスタック（docker-compose.e2e.yml、3100 番）に対して流す。LLM はスタブ。
import { defineConfig } from "@playwright/test";

export default defineConfig({
  testDir: "./e2e",
  timeout: 120_000,
  workers: 1, // 同じ DB を使うので、順に流す
  reporter: [["list"]],
  use: {
    baseURL: process.env.E2E_BASE_URL ?? "http://localhost:3100",
    browserName: "chromium", // Chrome と同じエンジン（同梱の Chromium）。Edge は未確認（ADR-010）
    viewport: { width: 1280, height: 900 },
    acceptDownloads: true,
  },
});

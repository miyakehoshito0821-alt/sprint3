// S-05 月次集計（04-screens.md S-05、API-24）
import { render, screen, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

const router = { push: vi.fn(), replace: vi.fn() };
vi.mock("next/navigation", () => ({
  useRouter: () => router,
  usePathname: () => "/reports/monthly",
}));

import { MonthlyView } from "@/components/reports/monthly";
import { ToastProvider } from "@/components/toast";

function json(body: unknown, status = 200) {
  return new Response(JSON.stringify(body), { status });
}

function renderView() {
  return render(
    <ToastProvider>
      <MonthlyView />
    </ToastProvider>,
  );
}

beforeEach(() => router.replace.mockReset());
afterEach(() => vi.unstubAllGlobals());

describe("S-05 月次集計", () => {
  it("新しい月から、件数・確定・平均作業時間（h:mm）・遵守率・目標の達成を出す", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(async () =>
        json({
          months: [
            {
              month: "2026-11",
              case_count: 3,
              confirmed_count: 2,
              avg_minutes: 45,
              on_time_rate: 100,
              target_met: true,
            },
            {
              month: "2026-10",
              case_count: 4,
              confirmed_count: 3,
              avg_minutes: 90,
              on_time_rate: 67,
              target_met: false,
            },
            {
              month: "2026-09",
              case_count: 1,
              confirmed_count: 0,
              avg_minutes: null,
              on_time_rate: null,
              target_met: null,
            },
          ],
        }),
      ),
    );
    renderView();

    const table = await screen.findByRole("table");
    expect(screen.getByRole("heading", { name: "月次集計" })).toBeTruthy();
    expect(
      screen.getByText(
        "受領日の月ごとに数えています。作業時間と期限遵守率は、確定した案件だけで計算します",
      ),
    ).toBeTruthy();
    const rows = within(table)
      .getAllByRole("row")
      .map((r) =>
        within(r)
          .queryAllByRole("cell")
          .map((c) => c.textContent),
      );
    expect(rows.slice(1)).toEqual([
      ["2026-11", "3", "2", "0:45", "100%", "達成"],
      ["2026-10", "4", "3", "1:30", "67%", "未達"],
      ["2026-09", "1", "0", "—", "—", "—"],
    ]);
    const missed = within(table).getByText("未達");
    expect(missed.className).toContain("text-judge-warn-foreground"); // 色と文字の両方（TC-078）
  });

  it("案件が 0 件なら空の表示を出す（E-03）", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(async () => json({ months: [] })),
    );
    renderView();

    expect(await screen.findByText("集計できる案件がまだありません")).toBeTruthy();
    expect(screen.queryByRole("table")).toBeNull();
  });

  it("取得中は読み込み中を出す（E-05）", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(() => new Promise(() => {})),
    );
    renderView();

    expect(await screen.findByText("読み込み中…")).toBeTruthy();
  });

  it("取得に失敗したら再読み込みの案内を出す（E-06）", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(async () => json({ error: { code: "E-INTERNAL", message: "x", details: [] } }, 500)),
    );
    renderView();

    expect(
      await screen.findByText("集計を取得できませんでした。再読み込みしてください"),
    ).toBeTruthy();
  });

  it("ログインが切れていたら S-01 へ移る", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(async () =>
        json({ error: { code: "E-UNAUTHORIZED", message: "x", details: [] } }, 401),
      ),
    );
    renderView();

    await vi.waitFor(() => expect(router.replace).toHaveBeenCalledWith("/login?expired=1"));
  });
});

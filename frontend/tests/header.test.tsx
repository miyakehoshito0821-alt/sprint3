// S-00 共通ヘッダー（04-screens.md S-00、API-02・API-03）
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

const router = { push: vi.fn(), replace: vi.fn() };
let pathname = "/cases";
vi.mock("next/navigation", () => ({
  useRouter: () => router,
  usePathname: () => pathname,
}));

import { AppHeader } from "@/components/layout/app-header";

const SESSION = {
  user: { id: "u", display_name: "山田 太郎" },
  expires_at: "2026-11-13T09:00:00Z",
};
const UNAUTHORIZED = {
  error: {
    code: "E-UNAUTHORIZED",
    message: "ログインの有効期間（8 時間）が切れました。もう一度ログインしてください",
    details: [],
  },
};

beforeEach(() => {
  router.push.mockReset();
  router.replace.mockReset();
  pathname = "/cases";
});
afterEach(() => vi.unstubAllGlobals());

describe("S-00 共通ヘッダー", () => {
  it("API-03 の操作者名を E-04 に出す", async () => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(new Response(JSON.stringify(SESSION))));
    const { container } = render(<AppHeader />);
    await waitFor(() =>
      expect(container.querySelector('[data-id="S-00.E-04"]')?.textContent).toBe("山田 太郎"),
    );
    for (const id of ["S-00.E-01", "S-00.E-02", "S-00.E-03", "S-00.E-05"]) {
      expect(container.querySelector(`[data-id="${id}"]`)).not.toBeNull();
    }
  });

  it("ログインが切れていれば S-01 に移り E-06 を出させる", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue(new Response(JSON.stringify(UNAUTHORIZED), { status: 401 })),
    );
    render(<AppHeader />);
    await waitFor(() => expect(router.replace).toHaveBeenCalledWith("/login?expired=1"));
  });

  it.each([
    ["/cases", "S-00.E-02"],
    ["/cases/abc/review", "S-00.E-02"],
    ["/reports/monthly", "S-00.E-03"],
  ])("%s では %s が選択中", async (path, activeId) => {
    pathname = path;
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(new Response(JSON.stringify(SESSION))));
    const { container } = render(<AppHeader />);
    const active = container.querySelector(`[data-id="${activeId}"]`);
    expect(active?.className).toContain("tab-active");
    const other = activeId === "S-00.E-02" ? "S-00.E-03" : "S-00.E-02";
    expect(container.querySelector(`[data-id="${other}"]`)?.className.split(" ")).toContain("tab");
  });

  it("ログアウトで API-02 を呼んで S-01 に移る", async () => {
    const fetchMock = vi
      .fn()
      .mockResolvedValueOnce(new Response(JSON.stringify(SESSION)))
      .mockResolvedValueOnce(new Response(null, { status: 204 }));
    vi.stubGlobal("fetch", fetchMock);
    render(<AppHeader />);
    fireEvent.click(screen.getByRole("button", { name: "ログアウト" }));
    await waitFor(() => expect(router.push).toHaveBeenCalledWith("/login"));
    expect(fetchMock.mock.calls[1][0]).toBe("/api/v1/sessions/current");
    expect(fetchMock.mock.calls[1][1].method).toBe("DELETE");
  });

  it("ログアウトが失敗しても S-01 に移る（07 API-02 の E-INTERNAL）", async () => {
    vi.stubGlobal(
      "fetch",
      vi
        .fn()
        .mockResolvedValueOnce(new Response(JSON.stringify(SESSION)))
        .mockResolvedValueOnce(new Response("{}", { status: 500 })),
    );
    render(<AppHeader />);
    fireEvent.click(screen.getByRole("button", { name: "ログアウト" }));
    await waitFor(() => expect(router.push).toHaveBeenCalledWith("/login"));
  });
});

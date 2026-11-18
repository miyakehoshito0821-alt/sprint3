// F-15 案件の削除（04-screens.md S-02.E-09・E-18、S-03.E-22、API-07）。TC-073 の画面の側。
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

const router = { push: vi.fn(), replace: vi.fn() };
vi.mock("next/navigation", () => ({ useRouter: () => router, usePathname: () => "/cases" }));

import { CaseDetailView } from "@/components/case-detail/case-detail";
import { CaseList } from "@/components/cases/case-list";
import { ToastProvider } from "@/components/toast";

function json(body: unknown, status = 200) {
  return new Response(JSON.stringify(body), { status });
}

function summary(over: Record<string, unknown> = {}) {
  return {
    id: "a",
    name: "EPC-A 社 配管",
    received_date: "2026-11-09",
    due_date: "2026-11-12",
    status: "確定済み",
    no_items: false,
    latest_version_no: 1,
    elapsed_minutes: 75,
    deadline_badge: "期限内",
    version: 1,
    ...over,
  };
}

const DESCRIPTION =
  "「EPC-A 社 配管」を削除します。原本の書類、抽出結果、修正と確定の履歴、すべての実行のトレースもまとめて消え、元に戻せません";

const q = (id: string) => document.querySelector(`[data-id="${id}"]`) as HTMLElement | null;

function deleteCalls(fetchMock: ReturnType<typeof vi.fn>) {
  return fetchMock.mock.calls.filter(([, init]) => (init as RequestInit)?.method === "DELETE");
}

function renderList() {
  return render(
    <ToastProvider>
      <CaseList />
    </ToastProvider>,
  );
}

function renderDetail() {
  return render(
    <ToastProvider>
      <CaseDetailView caseId="a" />
    </ToastProvider>,
  );
}

const DETAIL = {
  case: { ...summary({ status: "確認中", latest_version_no: null }), needs_rerun: false },
  documents: [],
  current_run: null,
  runs: [],
  customer_names: [],
  versions: [],
};

beforeEach(() => {
  router.push.mockReset();
  router.replace.mockReset();
});
afterEach(() => vi.unstubAllGlobals());

describe("S-02 一覧の行の「削除」", () => {
  it("確認ダイアログでキャンセルすると API-07 を呼ばず、行も残る（AC-15-1）", async () => {
    const fetchMock = vi.fn().mockResolvedValue(json({ cases: [summary()], has_running: false }));
    vi.stubGlobal("fetch", fetchMock);
    renderList();
    await waitFor(() => expect(q("S-02.E-09")).toBeTruthy());

    fireEvent.click(q("S-02.E-09")!);
    const dialog = q("S-02.E-18")!;
    expect(dialog.textContent).toContain("案件を削除しますか");
    expect(dialog.textContent).toContain(DESCRIPTION);
    fireEvent.click(screen.getByRole("button", { name: "キャンセル" }));

    await waitFor(() => expect(q("S-02.E-18")).toBeNull());
    expect(deleteCalls(fetchMock)).toHaveLength(0);
    expect(screen.getByText("EPC-A 社 配管")).toBeTruthy();
    expect(router.push).not.toHaveBeenCalled();
  });

  it("「削除する」で API-07 を呼び、一覧を取り直す", async () => {
    const fetchMock = vi
      .fn()
      .mockResolvedValueOnce(json({ cases: [summary()], has_running: false }))
      .mockResolvedValueOnce(new Response(null, { status: 204 }))
      .mockResolvedValueOnce(json({ cases: [], has_running: false }));
    vi.stubGlobal("fetch", fetchMock);
    renderList();
    await waitFor(() => expect(q("S-02.E-09")).toBeTruthy());

    fireEvent.click(q("S-02.E-09")!);
    fireEvent.click(screen.getByRole("button", { name: "削除する" }));

    await waitFor(() => expect(q("S-02.E-10")).toBeTruthy());
    expect(deleteCalls(fetchMock).map(([url]) => url)).toEqual(["/api/v1/cases/a"]);
    expect(q("S-02.E-18")).toBeNull();
  });

  it("実行中の行の「削除」は押せない（R-15-3）", async () => {
    vi.stubGlobal(
      "fetch",
      vi
        .fn()
        .mockResolvedValue(json({ cases: [summary({ status: "実行中" })], has_running: true })),
    );
    renderList();
    await waitFor(() => expect(q("S-02.E-09")).toBeTruthy());
    expect((q("S-02.E-09") as HTMLButtonElement).disabled).toBe(true);
  });

  it("E-STATE はトースト「実行中の案件は削除できません」", async () => {
    vi.stubGlobal(
      "fetch",
      vi
        .fn()
        .mockResolvedValueOnce(json({ cases: [summary()], has_running: false }))
        .mockResolvedValueOnce(
          json(
            {
              error: { code: "E-STATE", message: "実行中の案件は削除できません", details: [] },
            },
            409,
          ),
        )
        .mockResolvedValue(json({ cases: [summary({ status: "実行中" })], has_running: true })),
    );
    renderList();
    await waitFor(() => expect(q("S-02.E-09")).toBeTruthy());

    fireEvent.click(q("S-02.E-09")!);
    fireEvent.click(screen.getByRole("button", { name: "削除する" }));

    expect(await screen.findByText("実行中の案件は削除できません")).toBeTruthy();
  });
});

describe("S-03 の「案件を削除」", () => {
  it("同じ確認ダイアログを開き、「削除する」で API-07 を呼んで S-02 へ戻る", async () => {
    const fetchMock = vi
      .fn()
      .mockResolvedValueOnce(json(DETAIL))
      .mockResolvedValueOnce(new Response(null, { status: 204 }));
    vi.stubGlobal("fetch", fetchMock);
    renderDetail();
    await waitFor(() => expect(q("S-03.E-22")).toBeTruthy());

    fireEvent.click(q("S-03.E-22")!);
    expect(q("S-02.E-18")?.textContent).toContain(DESCRIPTION);
    fireEvent.click(screen.getByRole("button", { name: "削除する" }));

    await waitFor(() => expect(router.push).toHaveBeenCalledWith("/cases"));
    expect(deleteCalls(fetchMock).map(([url]) => url)).toEqual(["/api/v1/cases/a"]);
  });

  it("キャンセルすると何も呼ばない", async () => {
    const fetchMock = vi.fn().mockResolvedValue(json(DETAIL));
    vi.stubGlobal("fetch", fetchMock);
    renderDetail();
    await waitFor(() => expect(q("S-03.E-22")).toBeTruthy());

    fireEvent.click(q("S-03.E-22")!);
    fireEvent.click(screen.getByRole("button", { name: "キャンセル" }));

    await waitFor(() => expect(q("S-02.E-18")).toBeNull());
    expect(deleteCalls(fetchMock)).toHaveLength(0);
    expect(router.push).not.toHaveBeenCalled();
  });
});

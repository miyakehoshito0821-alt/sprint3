// S-02 案件一覧（04-screens.md S-02、API-04・API-05・API-09）。TC-017・TC-018 は画面内の絞り込み。
import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

const router = { push: vi.fn(), replace: vi.fn() };
vi.mock("next/navigation", () => ({ useRouter: () => router, usePathname: () => "/cases" }));

import { CaseList } from "@/components/cases/case-list";
import { ToastProvider } from "@/components/toast";
import { dueDateOf } from "@/lib/format";

function summary(over: Record<string, unknown>) {
  return {
    id: "id",
    name: "案件",
    received_date: "2026-11-09",
    due_date: "2026-11-12",
    status: "未実行",
    no_items: false,
    latest_version_no: null,
    elapsed_minutes: 75,
    deadline_badge: null,
    version: 1,
    ...over,
  };
}

const CASES = [
  summary({ id: "a", name: "EPC-A 社 配管", status: "確認中" }),
  summary({
    id: "b",
    name: "EPC-B 社 ライン",
    status: "確定済み",
    latest_version_no: 2,
    deadline_badge: "期限内",
  }),
  summary({ id: "c", name: "EPC-C 社 配管", status: "実行中", deadline_badge: "期限超過" }),
  summary({ id: "d", name: "EPC-D 社 タンク", status: "確認中", no_items: true }),
];

function json(body: unknown, status = 200) {
  return new Response(JSON.stringify(body), { status });
}

function renderPage() {
  return render(
    <ToastProvider>
      <CaseList />
    </ToastProvider>,
  );
}

const rows = (container: HTMLElement) => [...container.querySelectorAll('[data-id="S-02.E-05"]')];

beforeEach(() => {
  router.push.mockReset();
  router.replace.mockReset();
});
afterEach(() => {
  vi.unstubAllGlobals();
  vi.useRealTimers();
});

describe("S-02 案件一覧", () => {
  it("API-04 の順に並べ、状態・経過時間・期限のバッジを出す", async () => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(json({ cases: CASES, has_running: false })));
    const { container } = renderPage();
    await waitFor(() => expect(rows(container)).toHaveLength(4));
    const first = within(rows(container)[0] as HTMLElement);
    expect(first.getByText("EPC-A 社 配管")).toBeTruthy();
    expect(container.querySelectorAll('[data-id="S-02.E-07"]')[0].textContent).toBe("1:15");
    const statuses = [...container.querySelectorAll('[data-id="S-02.E-06"]')].map(
      (e) => e.textContent,
    );
    expect(statuses).toEqual(["確認中", "確定済み v2", "実行中", "確認中（品目なし）"]);
    const badges = [...container.querySelectorAll('[data-id="S-02.E-08"]')].map(
      (e) => e.textContent,
    );
    expect(badges).toEqual(["", "期限内", "期限超過", ""]);
  });

  it("TC-017 状態「確定済み」で絞り込むと確定済みだけが出る", async () => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(json({ cases: CASES, has_running: false })));
    const { container } = renderPage();
    await waitFor(() => expect(rows(container)).toHaveLength(4));
    fireEvent.change(container.querySelector('[data-id="S-02.E-02"]') as HTMLSelectElement, {
      target: { value: "確定済み" },
    });
    expect(rows(container).map((r) => r.querySelector("td")?.textContent)).toEqual([
      "EPC-B 社 ライン",
    ]);
  });

  it("TC-018 案件名の一部で検索すると、それを含む案件だけが出る。合わなければ E-19", async () => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(json({ cases: CASES, has_running: false })));
    const { container } = renderPage();
    await waitFor(() => expect(rows(container)).toHaveLength(4));
    const search = screen.getByPlaceholderText("案件名で検索");
    fireEvent.change(search, { target: { value: "配管" } });
    expect(rows(container).map((r) => r.querySelector("td")?.textContent)).toEqual([
      "EPC-A 社 配管",
      "EPC-C 社 配管",
    ]);
    fireEvent.change(search, { target: { value: "存在しない" } });
    expect(container.querySelector('[data-id="S-02.E-19"]')?.textContent).toBe(
      "条件に合う案件はありません",
    );
  });

  it("0 件なら E-10、取得に失敗したら E-22", async () => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(json({ cases: [], has_running: false })));
    const empty = renderPage();
    await waitFor(() =>
      expect(empty.container.querySelector('[data-id="S-02.E-10"]')).not.toBeNull(),
    );
    empty.unmount();
    vi.stubGlobal(
      "fetch",
      vi
        .fn()
        .mockResolvedValue(json({ error: { code: "E-INTERNAL", message: "x", details: [] } }, 500)),
    );
    const failed = renderPage();
    await waitFor(() =>
      expect(failed.container.querySelector('[data-id="S-02.E-22"]')?.textContent).toBe(
        "一覧を取得できませんでした。再読み込みしてください",
      ),
    );
  });

  it("実行中の案件の削除は押せず、ツールチップを出す", async () => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(json({ cases: CASES, has_running: true })));
    const { container } = renderPage();
    await waitFor(() => expect(rows(container)).toHaveLength(4));
    const deletes = container.querySelectorAll<HTMLButtonElement>('[data-id="S-02.E-09"]');
    expect(deletes[2].disabled).toBe(true);
    expect(deletes[2].title).toBe("実行中の案件は削除できません");
    expect(deletes[0].disabled).toBe(false);
  });

  it("行を押すと S-03 を開く", async () => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(json({ cases: CASES, has_running: false })));
    const { container } = renderPage();
    await waitFor(() => expect(rows(container)).toHaveLength(4));
    fireEvent.click(rows(container)[1]);
    expect(router.push).toHaveBeenCalledWith("/cases/b");
  });
});

describe("S-02 新規案件ダイアログ", () => {
  it("受領日を変えると回答期限をその場で計算し直す", async () => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(json({ cases: [], has_running: false })));
    renderPage();
    fireEvent.click(await screen.findByRole("button", { name: "＋ 新規案件" }));
    fireEvent.change(screen.getByLabelText("受領日"), { target: { value: "2026-11-13" } });
    expect(document.querySelector('[data-id="S-02.E-14"]')?.textContent).toContain("2026-11-18");
    expect(dueDateOf("2026-11-09")).toBe("2026-11-12");
  });

  it("登録すると API-05、続けて書類を API-09 で上げ、S-03 に移る", async () => {
    const fetchMock = vi
      .fn()
      .mockResolvedValueOnce(json({ cases: [], has_running: false }))
      .mockResolvedValueOnce(json({ case: summary({ id: "new", version: 1 }) }, 201))
      .mockResolvedValueOnce(
        json(
          { documents: [], case: { ...summary({ id: "new", version: 2 }), needs_rerun: false } },
          201,
        ),
      );
    vi.stubGlobal("fetch", fetchMock);
    renderPage();
    fireEvent.click(await screen.findByRole("button", { name: "＋ 新規案件" }));
    fireEvent.change(screen.getByLabelText("案件名"), { target: { value: "新しい案件" } });
    fireEvent.change(screen.getByLabelText("受領日"), { target: { value: "2026-11-13" } });
    const file = new File(["%PDF-1.4"], "仕様書.pdf", { type: "application/pdf" });
    fireEvent.change(
      document.querySelector('[data-id="S-02.E-15"] input[type=file]') as HTMLInputElement,
      {
        target: { files: [file] },
      },
    );
    fireEvent.click(screen.getByRole("button", { name: "登録" }));
    await waitFor(() => expect(router.push).toHaveBeenCalledWith("/cases/new"));
    expect(JSON.parse(fetchMock.mock.calls[1][1].body)).toEqual({
      name: "新しい案件",
      received_date: "2026-11-13",
      customer_names: [],
    });
    expect(fetchMock.mock.calls[2][0]).toBe("/api/v1/cases/new/documents");
    const form = fetchMock.mock.calls[2][1].body as FormData;
    expect(form.get("version")).toBe("1");
    expect((form.get("files") as File).name).toBe("仕様書.pdf");
  });

  it("顧客名は 1 行に 1 社で送り、空の行は捨てる（E-24、R-02-6）", async () => {
    const fetchMock = vi
      .fn()
      .mockResolvedValueOnce(json({ cases: [], has_running: false }))
      .mockResolvedValueOnce(json({ case: summary({ id: "new", version: 1 }) }, 201));
    vi.stubGlobal("fetch", fetchMock);
    renderPage();
    fireEvent.click(await screen.findByRole("button", { name: "＋ 新規案件" }));
    fireEvent.change(screen.getByLabelText("案件名"), { target: { value: "新しい案件" } });
    expect(screen.getByText("AI に渡す前に伏せ字にします")).toBeTruthy();
    fireEvent.change(screen.getByLabelText("顧客名（任意）"), {
      target: { value: " EPC-A 株式会社 \n\nNihon Plant\n" },
    });

    fireEvent.click(screen.getByRole("button", { name: "登録" }));

    await waitFor(() => expect(router.push).toHaveBeenCalledWith("/cases/new"));
    expect(JSON.parse(fetchMock.mock.calls[1][1].body).customer_names).toEqual([
      "EPC-A 株式会社",
      "Nihon Plant",
    ]);
  });

  it("顧客名が規則に反すると E-24 の直下（E-25）に文言を出す", async () => {
    const message = "顧客名は 5 社までです";
    vi.stubGlobal(
      "fetch",
      vi
        .fn()
        .mockResolvedValueOnce(json({ cases: [], has_running: false }))
        .mockResolvedValueOnce(
          json(
            {
              error: {
                code: "E-VALIDATION",
                message,
                details: [{ field: "customer_names", rule: "R-02-6", message }],
              },
            },
            400,
          ),
        ),
    );
    renderPage();
    fireEvent.click(await screen.findByRole("button", { name: "＋ 新規案件" }));
    fireEvent.change(screen.getByLabelText("案件名"), { target: { value: "新しい案件" } });
    fireEvent.click(screen.getByRole("button", { name: "登録" }));

    await waitFor(() =>
      expect(document.querySelector('[data-id="S-02.E-25"]')?.textContent).toBe(message),
    );
    expect(document.querySelector('[data-id="S-02.E-17"]')).toBeNull();
  });

  it("規則に反すると E-12 の直下（E-17）に文言を出し、ダイアログは開いたまま", async () => {
    vi.stubGlobal(
      "fetch",
      vi
        .fn()
        .mockResolvedValueOnce(json({ cases: [], has_running: false }))
        .mockResolvedValueOnce(
          json(
            { error: { code: "E-DUPLICATE-NAME", message: "既に存在する案件名です", details: [] } },
            409,
          ),
        ),
    );
    renderPage();
    fireEvent.click(await screen.findByRole("button", { name: "＋ 新規案件" }));
    fireEvent.change(screen.getByLabelText("案件名"), { target: { value: "重複" } });
    fireEvent.click(screen.getByRole("button", { name: "登録" }));
    await waitFor(() =>
      expect(document.querySelector('[data-id="S-02.E-17"]')?.textContent).toBe(
        "既に存在する案件名です",
      ),
    );
    expect(document.querySelector('[data-id="S-02.E-11"]')).not.toBeNull();
    expect(router.push).not.toHaveBeenCalled();
  });

  it("対応しない書類をドロップすると E-15 の直下に文言を出し、送る対象に入れない", async () => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(json({ cases: [], has_running: false })));
    renderPage();
    fireEvent.click(await screen.findByRole("button", { name: "＋ 新規案件" }));
    const bad = new File(["x"], "古い.xls");
    fireEvent.change(
      document.querySelector('[data-id="S-02.E-15"] input[type=file]') as HTMLInputElement,
      {
        target: { files: [bad] },
      },
    );
    expect(
      screen.getByText("対応していない形式です（.xlsx / .pdf / .eml のみ）: 古い.xls"),
    ).toBeTruthy();
  });
});

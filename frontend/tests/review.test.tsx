// S-04 確認・修正の表示（04-screens.md S-04、API-14〜API-16）
import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

const router = { push: vi.fn(), replace: vi.fn() };
vi.mock("next/navigation", () => ({
  useRouter: () => router,
  usePathname: () => "/cases/c1/review",
}));

import { ReviewView } from "@/components/review/review";
import { ToastProvider } from "@/components/toast";
import { FIELD_NAMES, type FieldCell, type FieldName } from "@/lib/api/items";

function json(body: unknown, status = 200) {
  return new Response(JSON.stringify(body), { status });
}

function cell(itemId: string, name: FieldName, over: Partial<FieldCell> = {}): FieldCell {
  return {
    item_id: itemId,
    field_name: name,
    value: name === "rem" ? null : `${name}-${itemId}`,
    judgement: "ok",
    confirmed: false,
    reason: null,
    auto_fixed: false,
    manually_edited: false,
    inch_original: null,
    ...over,
  };
}

function line(
  itemId: string,
  no: number,
  over: Partial<Record<FieldName, Partial<FieldCell>>> = {},
) {
  return {
    item_id: itemId,
    line_no: no,
    is_manually_added: false,
    source_label: "ItemList.xlsx",
    fields: FIELD_NAMES.map((name) => cell(itemId, name, over[name])),
  };
}

function items(over: Record<string, unknown> = {}) {
  return {
    case: {
      id: "c1",
      name: "EPC-A 社 配管",
      received_date: "2026-11-10",
      due_date: "2026-11-13",
      status: "確認中",
      no_items: false,
      latest_version_no: null,
      elapsed_minutes: 30,
      deadline_badge: null,
      version: 5,
      needs_rerun: false,
    },
    lines: [
      line("i1", 1, {
        od: {
          value: "114.30",
          judgement: "warn",
          reason: "寸法表にありません",
          inch_original: '4.5"',
        },
        qty: { value: "20", auto_fixed: true },
      }),
      line("i2", 2),
      line("i3", 3, {
        deliv: { value: null, judgement: "check", reason: "判読できません" },
        wt: { judgement: "warn", confirmed: true, reason: "確認済みの警告" },
      }),
    ],
    unresolved_count: { warn: 1, check: 1 },
    latest_version: null,
    last_run_finished_at: "2026-11-12T01:06:00Z",
    ...over,
  };
}

function detail(over: Record<string, unknown> = {}) {
  return {
    field: {
      ...cell("i1", "od", { value: "114.30", judgement: "warn", reason: "寸法表にありません" }),
      inch_original: '4.5"',
      auto_fixed_from: null,
      auto_fix_reason: null,
      confirmed_comment: null,
      confirmed_by_name: null,
      confirmed_at: null,
    },
    citations: [
      {
        document_id: "d-pdf",
        file_name: "Spec.pdf",
        kind: "pdf",
        location: "2 ページ 表 1 の 3 行目",
        page: 2,
        text_snippet: '4.5"',
      },
    ],
    conflicts: [],
    histories: [],
    ...over,
  };
}

let fetchMock: ReturnType<typeof vi.fn>;

function routeFetch(responses: { items?: unknown; detail?: unknown; itemsStatus?: number }) {
  fetchMock = vi.fn(async (input: RequestInfo | URL) => {
    const url = String(input);
    if (url.endsWith("/detail")) return json(responses.detail ?? detail());
    if (url.endsWith("/items"))
      return json(responses.items ?? items(), responses.itemsStatus ?? 200);
    return json({}, 404);
  });
  vi.stubGlobal("fetch", fetchMock);
}

function renderView() {
  return render(
    <ToastProvider>
      <ReviewView caseId="c1" />
    </ToastProvider>,
  );
}

function cellAt(no: number, column: number): HTMLElement {
  const table = screen.getByRole("table");
  const row = within(table).getAllByRole("row")[no]; // 0 は見出し
  return within(row).getAllByRole("cell")[column + 1]; // 0 は No
}

beforeEach(() => {
  router.push.mockReset();
  router.replace.mockReset();
});
afterEach(() => vi.unstubAllGlobals());

describe("S-04 の上部と表", () => {
  it("案件名・補足・確定まで残りの件数を出す（E-02〜E-05）", async () => {
    routeFetch({});
    renderView();

    expect(await screen.findByRole("heading", { name: "EPC-A 社 配管" })).toBeTruthy();
    expect(screen.getByText("確認中 ・ 品目 3 行 ・ 最後の実行 2026-11-12 10:06")).toBeTruthy();
    const remain = document.querySelector('[data-id="S-04.E-03"]') as HTMLElement;
    expect(within(remain).getByText("2")).toBeTruthy();
    expect(within(remain).getByText("警告 1")).toBeTruthy();
    expect(within(remain).getByText("要確認 1")).toBeTruthy();
  });

  it("残りが 0 なら数を主の色にする（E-03）", async () => {
    routeFetch({ items: items({ unresolved_count: { warn: 0, check: 0 } }) });
    renderView();

    await screen.findByRole("table");
    const remain = document.querySelector('[data-id="S-04.E-03"] .remain-num') as HTMLElement;
    expect(remain.textContent).toBe("0");
    expect(remain.className).toContain("text-primary");
  });

  it("各行の値・空欄の「—」・判定の色・自動と手の印・引用元を出す（E-10〜E-13）", async () => {
    const data = items();
    data.lines[1].is_manually_added = true;
    data.lines[1].source_label = "手入力（山田 太郎、2026-11-12 10:25）";
    data.lines[1].fields[0].manually_edited = true;
    routeFetch({ items: data });
    renderView();
    await screen.findByRole("table");

    const headers = screen.getAllByRole("columnheader").map((h) => h.textContent);
    expect(headers.slice(0, 13)).toEqual([
      "No",
      "品名",
      "規格",
      "グレード",
      "外径 (mm)",
      "肉厚 (mm)",
      "長さ",
      "端部",
      "数量",
      "単位",
      "納期",
      "備考",
      "引用元",
    ]);
    expect(cellAt(1, 3).textContent).toBe("114.30");
    expect(cellAt(1, 3).className).toContain("cell-warn");
    expect(cellAt(1, 7).textContent).toBe("20自動");
    expect(cellAt(1, 10).textContent).toBe("—");
    expect(cellAt(3, 9).className).toContain("cell-check");
    expect(cellAt(3, 4).className).toContain("cell-done"); // 確認済みの警告
    expect(cellAt(2, 0).textContent).toBe("desc-i2手");
    expect(cellAt(1, 11).textContent).toBe("ItemList.xlsx");
    expect(cellAt(2, 11).textContent).toBe("手入力（山田 太郎、2026-11-12 10:25）");
  });

  it("未解消だけ表示で、未解消の行だけに絞る（E-07）", async () => {
    routeFetch({});
    renderView();
    await screen.findByRole("table");

    fireEvent.click(screen.getByLabelText("未解消だけ表示"));

    const rows = within(screen.getByRole("table")).getAllByRole("row");
    expect(rows.map((r) => within(r).queryAllByRole("cell")[0]?.textContent)).toEqual([
      undefined,
      "1",
      "3",
    ]);
  });

  it("品目が 0 行なら品目なしの表示を出す（E-26）", async () => {
    routeFetch({ items: items({ lines: [], unresolved_count: { warn: 0, check: 0 } }) });
    renderView();

    expect(await screen.findByText("書類から品目を読み取れませんでした")).toBeTruthy();
    expect(screen.queryByRole("table")).toBeNull();
  });

  it("取得中は読み込み中を出す（E-33）", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(() => new Promise(() => {})),
    );
    renderView();

    expect(await screen.findByText("読み込み中…")).toBeTruthy();
    expect(
      screen.getByText("セルを選ぶと、原本の該当箇所・判定の理由・履歴がここに出ます。"),
    ).toBeTruthy();
  });

  it("取得に失敗したら表の位置に再読み込みの案内を出す（API-14 の E-INTERNAL）", async () => {
    routeFetch({
      items: { error: { code: "E-INTERNAL", message: "x", details: [] } },
      itemsStatus: 500,
    });
    renderView();

    expect(
      await screen.findByText("品目を読み込めませんでした。再読み込みしてください"),
    ).toBeTruthy();
  });

  it("結果の無い案件は S-03 へ戻してトーストを出す（API-14 の E-STATE）", async () => {
    routeFetch({
      items: {
        error: { code: "E-STATE", message: "この案件にはまだ結果がありません", details: [] },
      },
      itemsStatus: 409,
    });
    renderView();

    await waitFor(() => expect(router.push).toHaveBeenCalledWith("/cases/c1"));
    expect(await screen.findByText("この案件にはまだ結果がありません")).toBeTruthy();
  });
});

describe("次の未解消へ（E-06）", () => {
  it("行→列の順に未解消のセルを選び、最後なら最初に戻る", async () => {
    routeFetch({});
    renderView();
    await screen.findByRole("table");
    const next = screen.getByRole("button", { name: "次の未解消へ ↓" });

    fireEvent.click(next);
    await waitFor(() => expect(cellAt(1, 3).className).toContain("cell-selected"));
    fireEvent.click(next);
    await waitFor(() => expect(cellAt(3, 9).className).toContain("cell-selected"));
    fireEvent.click(next);
    await waitFor(() => expect(cellAt(1, 3).className).toContain("cell-selected"));
  });

  it("未解消が無ければトーストを出す", async () => {
    const data = items({ unresolved_count: { warn: 0, check: 0 } });
    data.lines = [line("i2", 1)];
    routeFetch({ items: data });
    renderView();
    await screen.findByRole("table");

    fireEvent.click(screen.getByRole("button", { name: "次の未解消へ ↓" }));

    expect(await screen.findByText("未解消の項目はありません")).toBeTruthy();
  });
});

describe("サイドパネル（E-16〜E-19, E-22, E-28）", () => {
  it("PDF の引用元は位置とページの画像、該当テキストの強調を出す（R-09-1）", async () => {
    routeFetch({});
    renderView();
    await screen.findByRole("table");

    fireEvent.click(cellAt(1, 3));

    const side = document.querySelector('[data-id="S-04.E-16"]') as HTMLElement;
    expect(await within(side).findByText("No 1 ・ 外径 (mm)")).toBeTruthy();
    expect(within(side).getByText("警告")).toBeTruthy();
    expect(within(side).getByText("寸法表にありません")).toBeTruthy();
    expect(side.querySelector('[data-id="S-04.E-28"]')?.textContent).toBe(
      '原本の表記: 4.5" → mm に換算',
    );
    const image = within(side).getByRole("img") as HTMLImageElement;
    expect(new URL(image.src).pathname).toBe("/api/v1/documents/d-pdf/pages/2.png");
    expect(image.getAttribute("alt")).toBe("Spec.pdf の 2 ページ");
    expect(within(side).getByText("2 ページ 表 1 の 3 行目")).toBeTruthy();
    expect(side.querySelector("mark")?.textContent).toBe('4.5"');
    expect(fetchMock).toHaveBeenCalledWith(
      "/api/v1/cases/c1/items/i1/fields/od/detail",
      expect.anything(),
    );
  });

  it(".xlsx はシート名・セル番地・セルの値、.eml は本文の該当行を強調して出す（R-09-2, R-09-3）", async () => {
    routeFetch({
      detail: detail({
        citations: [
          {
            document_id: "d-x",
            file_name: "ItemList.xlsx",
            kind: "xlsx",
            location: "Item List!E5",
            page: null,
            text_snippet: "168.3",
          },
          {
            document_id: "d-m",
            file_name: "RFQ.eml",
            kind: "eml",
            location: "本文 7 行目",
            page: null,
            text_snippet: "Elbow 90deg x 20 pcs",
          },
        ],
      }),
    });
    renderView();
    await screen.findByRole("table");

    fireEvent.click(cellAt(1, 3));

    await screen.findByText("Item List");
    const preview = document.querySelector('[data-id="S-04.E-17"]') as HTMLElement;
    expect(within(preview).getByText("E5")).toBeTruthy();
    expect(within(preview).getByText("168.3")).toBeTruthy();
    expect(within(preview).getByText("RFQ.eml ・ 本文 7 行目")).toBeTruthy();
    expect(preview.querySelector("mark")?.textContent).toBe("Elbow 90deg x 20 pcs");
  });

  it("自動修正の前後・確認済みのコメント・履歴を出す（E-19, E-31, E-22）", async () => {
    routeFetch({
      detail: detail({
        field: {
          ...cell("i1", "qty", { value: "20", auto_fixed: true, confirmed: true }),
          auto_fixed_from: "2O",
          auto_fix_reason: "原本を読み直して O を 0 に直した",
          confirmed_comment: "顧客に確認済み",
          confirmed_by_name: "山田 太郎",
          confirmed_at: "2026-11-12T01:22:00Z",
        },
        histories: [
          {
            action_type: "edit",
            before_value: null,
            after_value: "20",
            comment: null,
            user_name: "山田 太郎",
            created_at: "2026-11-12T01:20:00Z",
          },
          {
            action_type: "confirm",
            before_value: null,
            after_value: null,
            comment: "顧客に確認済み",
            user_name: "山田 太郎",
            created_at: "2026-11-12T01:22:00Z",
          },
        ],
      }),
    });
    renderView();
    await screen.findByRole("table");

    fireEvent.click(cellAt(1, 7));

    const side = document.querySelector('[data-id="S-04.E-16"]') as HTMLElement;
    await within(side).findByText("確認済み");
    expect(side.querySelector('[data-id="S-04.E-19"]')?.textContent).toContain("2O → 20");
    expect(within(side).getByText("原本を読み直して O を 0 に直した")).toBeTruthy();
    expect(side.querySelector('[data-id="S-04.E-31"]')?.textContent).toContain("顧客に確認済み");
    const history = side.querySelector('[data-id="S-04.E-22"]') as HTMLElement;
    expect(history.textContent).toContain("2026-11-12 10:20 山田 太郎 ・ 手修正 （空欄） → 20");
    expect(history.textContent).toContain("2026-11-12 10:22 山田 太郎 ・ 確認済み: 顧客に確認済み");
  });

  it("手で追加した行は原本の引用元が無いことを出す（R-09-5）", async () => {
    const data = items();
    data.lines[1].is_manually_added = true;
    data.lines[1].source_label = "手入力（山田 太郎、2026-11-12 10:25）";
    routeFetch({ items: data, detail: detail({ citations: [] }) });
    renderView();
    await screen.findByRole("table");

    fireEvent.click(cellAt(2, 0));

    expect(
      await screen.findByText("手入力（山田 太郎、2026-11-12 10:25）。原本の引用元はありません"),
    ).toBeTruthy();
    const history = document.querySelector('[data-id="S-04.E-22"]') as HTMLElement;
    expect(history.textContent).toContain("手修正・確認済みの履歴はありません");
  });
});

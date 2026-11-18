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
import { FIELD_NAMES, type FieldCell, type FieldName, type Items } from "@/lib/api/items";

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

function items(over: Partial<Items> = {}): Items {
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
  } as Items;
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

    const heading = await screen.findByRole("heading", { name: "EPC-A 社 配管" });
    expect(heading.nextElementSibling?.textContent).toBe(
      "確認中 ・ 品目 3 行 ・ 最後の実行 2026-11-12 10:06 ・ " +
        "要確認・警告が 2 件残っています。値を直すか「確認済み」にすると確定できます",
    );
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
    await within(side).findByText("自動修正");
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

// ---------------------------------------------------------------- Task 27: 編集（API-17〜API-20）

import { RemainCounter } from "@/components/review/remain-counter";
import { cellClass } from "@/components/review/item-table";

type Call = { method: string; url: string; body: unknown };

function routeEdits(handle: (call: Call) => Response | undefined, base = items()) {
  const calls: Call[] = [];
  fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    const call = {
      method: init?.method ?? "GET",
      url: String(input),
      body: init?.body ? JSON.parse(String(init.body)) : undefined,
    };
    calls.push(call);
    const handled = handle(call);
    if (handled) return handled;
    if (call.url.endsWith("/detail")) return json(detail());
    if (call.url.endsWith("/items") && call.method === "GET") return json(base);
    return json({}, 404);
  });
  vi.stubGlobal("fetch", fetchMock);
  return calls;
}

function change(over: Partial<FieldCell>, counts = { warn: 0, check: 1 }, version = 6) {
  return json({
    affected_fields: [cell("i1", "od", { value: "114.30", manually_edited: true, ...over })],
    unresolved_count: counts,
    new_version: version,
  });
}

describe("TC-138 画面の部品（残り件数・判定のクラス・確定ボタン）", () => {
  it("TC-138 残り 0 件なら数が主の色で、確定ボタンが押せる", () => {
    render(<RemainCounter counts={{ warn: 0, check: 0 }} needsRerun={false} lineCount={3} />);
    expect(screen.getByText("0").className).toContain("text-primary");
    expect((screen.getByRole("button", { name: "確定する" }) as HTMLButtonElement).disabled).toBe(
      false,
    );
  });

  it("TC-138 1 件以上残れば押せない", () => {
    render(<RemainCounter counts={{ warn: 1, check: 2 }} needsRerun={false} lineCount={3} />);
    expect(screen.getByText("3").className).not.toContain("text-primary");
    expect((screen.getByRole("button", { name: "確定する" }) as HTMLButtonElement).disabled).toBe(
      true,
    );
  });

  it("TC-138 書類が変わったか、品目が 0 行なら押せない（R-12-2, R-12-3）", () => {
    const { rerender } = render(
      <RemainCounter counts={{ warn: 0, check: 0 }} needsRerun lineCount={3} />,
    );
    expect((screen.getByRole("button", { name: "確定する" }) as HTMLButtonElement).disabled).toBe(
      true,
    );
    rerender(<RemainCounter counts={{ warn: 0, check: 0 }} needsRerun={false} lineCount={0} />);
    expect((screen.getByRole("button", { name: "確定する" }) as HTMLButtonElement).disabled).toBe(
      true,
    );
  });

  it("TC-138 判定ごとにセルのクラスが付く", () => {
    expect(cellClass(cell("i", "od"))).toBe("cell-ok");
    expect(cellClass(cell("i", "od", { judgement: "check" }))).toBe("cell-check");
    expect(cellClass(cell("i", "od", { judgement: "warn" }))).toBe("cell-warn");
    expect(cellClass(cell("i", "od", { judgement: "warn", confirmed: true }))).toBe("cell-done");
  });
});

describe("確定できない理由（E-09）", () => {
  it("残り・書類の変更・品目 0 行の順に理由を出す", async () => {
    routeEdits(() => undefined);
    renderView();

    expect(
      await screen.findByText(
        "要確認・警告が 2 件残っています。値を直すか「確認済み」にすると確定できます",
      ),
    ).toBeTruthy();
  });
});

describe("値を直す（E-30）・候補（E-20）・確認済み（E-21）", () => {
  it("反映すると API-17 を呼び、セルの判定と残り件数を応答どおりに変える", async () => {
    const calls = routeEdits((call) =>
      call.method === "PATCH" ? change({ value: "168.30", judgement: "ok" }) : undefined,
    );
    renderView();
    await screen.findByRole("table");
    fireEvent.click(cellAt(1, 3));
    const input = (await screen.findByLabelText("値を直す")) as HTMLInputElement;
    expect(input.value).toBe("114.30");
    expect(input.placeholder).toBe("mm で入力");

    fireEvent.change(input, { target: { value: "168.30" } });
    fireEvent.click(screen.getByRole("button", { name: "反映" }));

    expect(await screen.findByText("値を反映し、検証をかけ直しました")).toBeTruthy();
    expect(calls.find((c) => c.method === "PATCH")).toEqual({
      method: "PATCH",
      url: "/api/v1/cases/c1/items/i1/fields/od",
      body: { version: 5, value: "168.30", reason: null },
    });
    await waitFor(() => expect(cellAt(1, 3).className).toContain("cell-ok"));
    expect(cellAt(1, 3).textContent).toBe("168.30手");
    const remain = document.querySelector('[data-id="S-04.E-03"] .remain-num') as HTMLElement;
    expect(remain.textContent).toBe("1");
  });

  it("修正理由を入れて反映すると、値と一緒に送る（E-34、R-10-2）", async () => {
    const calls = routeEdits((call) =>
      call.method === "PATCH" ? change({ value: "168.30", judgement: "ok" }) : undefined,
    );
    renderView();
    await screen.findByRole("table");
    fireEvent.click(cellAt(1, 3));
    fireEvent.change(await screen.findByLabelText("値を直す"), { target: { value: "168.30" } });
    fireEvent.change(screen.getByPlaceholderText("修正理由（任意）例: 図面で WT 6.02 を確認"), {
      target: { value: " 図面で確認 " },
    });

    fireEvent.click(screen.getByRole("button", { name: "反映" }));

    await waitFor(() =>
      expect(calls.find((c) => c.method === "PATCH")?.body).toEqual({
        version: 5,
        value: "168.30",
        reason: "図面で確認",
      }),
    );
  });

  it("履歴の手修正には、修正理由があれば「（理由: …）」を付ける", async () => {
    routeEdits((call) =>
      call.url.endsWith("/detail")
        ? json(
            detail({
              histories: [
                {
                  action_type: "edit",
                  before_value: "60.3",
                  after_value: "168.30",
                  comment: "図面で確認",
                  user_name: "山田 太郎",
                  created_at: "2026-11-12T01:20:00Z",
                },
                {
                  action_type: "edit",
                  before_value: "168.30",
                  after_value: "168.3",
                  comment: null,
                  user_name: "山田 太郎",
                  created_at: "2026-11-12T01:21:00Z",
                },
              ],
            }),
          )
        : undefined,
    );
    renderView();
    await screen.findByRole("table");

    fireEvent.click(cellAt(1, 3));

    const history = await waitFor(() => {
      const element = document.querySelector('[data-id="S-04.E-22"]');
      expect(element?.textContent).toContain("理由");
      return element as HTMLElement;
    });
    expect(history.textContent).toContain("手修正 60.3 → 168.30（理由: 図面で確認）");
    expect(history.textContent).toContain("手修正 168.30 → 168.3");
    expect(history.textContent).not.toContain("168.3（理由");
  });

  it("外径が mm の数字でなければ送らずに直下に文言を出す（R-10-4）", async () => {
    const calls = routeEdits(() => undefined);
    renderView();
    await screen.findByRole("table");
    fireEvent.click(cellAt(1, 3));
    fireEvent.change(await screen.findByLabelText("値を直す"), { target: { value: '6 5/8"' } });

    fireEvent.click(screen.getByRole("button", { name: "反映" }));

    expect(
      await screen.findByText("外径・肉厚は mm の数字で入力してください（小数第 2 位まで）"),
    ).toBeTruthy();
    expect(calls.some((c) => c.method === "PATCH")).toBe(false);
  });

  it("サーバーの入力エラーは E-30 の直下に details の文言を出す", async () => {
    routeEdits((call) =>
      call.method === "PATCH"
        ? json(
            {
              error: {
                code: "E-VALIDATION",
                message: "入力の内容を確かめてください",
                details: [{ field: "value", rule: "", message: "入力の内容を確かめてください" }],
              },
            },
            400,
          )
        : undefined,
    );
    renderView();
    await screen.findByRole("table");
    fireEvent.click(cellAt(1, 0));
    fireEvent.change(await screen.findByLabelText("値を直す"), { target: { value: "x" } });

    fireEvent.click(screen.getByRole("button", { name: "反映" }));

    const editor = document.querySelector('[data-id="S-04.E-30"]')?.parentElement as HTMLElement;
    expect(await within(editor).findByText("入力の内容を確かめてください")).toBeTruthy();
  });

  it("食い違いの候補を押すと、その候補で API-17 を呼ぶ", async () => {
    const calls = routeEdits((call) => {
      if (call.url.endsWith("/detail"))
        return json(
          detail({
            conflicts: [
              {
                candidate_id: "cand-1",
                candidate_value: "122",
                document_id: "d-pdf",
                file_name: "Spec.pdf",
                location: "p.5 数量表",
                page: 5,
                text_snippet: "122",
              },
            ],
          }),
        );
      if (call.method === "PATCH") return change({ value: "122", judgement: "ok" });
      return undefined;
    });
    renderView();
    await screen.findByRole("table");
    fireEvent.click(cellAt(1, 3));

    fireEvent.click(await screen.findByRole("button", { name: "122（Spec.pdf p.5 数量表）" }));

    await waitFor(() =>
      expect(calls.find((c) => c.method === "PATCH")?.body).toEqual({
        version: 5,
        candidate_id: "cand-1",
      }),
    );
  });

  it("コメントが空のままでも API-18 を呼んで確認済みにする（ADR-012）", async () => {
    const calls = routeEdits((call) =>
      call.method === "POST" && call.url.endsWith("/confirmations")
        ? change({ value: "114.30", judgement: "warn", confirmed: true, manually_edited: false })
        : undefined,
    );
    renderView();
    await screen.findByRole("table");
    fireEvent.click(cellAt(1, 3));
    const comment = await screen.findByPlaceholderText(
      "（任意）確かめた内容（例: 技術部門 田中氏に確認済み、特寸対応可）",
    );

    fireEvent.click(screen.getByRole("button", { name: "確認済みにする" }));

    expect(await screen.findByText("確認済みにしました")).toBeTruthy();
    expect(screen.queryByText("理由のコメントを入力してください")).toBeNull();
    expect(calls.find((c) => c.url.endsWith("/confirmations"))?.body).toEqual({
      version: 5,
      comment: null,
    });
    await waitFor(() => expect(cellAt(1, 3).className).toContain("cell-done"));
    expect(comment).toBeTruthy();
  });

  it("コメントを入れれば、そのコメントで確認済みにする", async () => {
    const calls = routeEdits((call) =>
      call.method === "POST" && call.url.endsWith("/confirmations")
        ? change({ value: "114.30", judgement: "warn", confirmed: true, manually_edited: false })
        : undefined,
    );
    renderView();
    await screen.findByRole("table");
    fireEvent.click(cellAt(1, 3));
    fireEvent.change(
      await screen.findByPlaceholderText(
        "（任意）確かめた内容（例: 技術部門 田中氏に確認済み、特寸対応可）",
      ),
      { target: { value: " 特寸で対応可 " } },
    );

    fireEvent.click(screen.getByRole("button", { name: "確認済みにする" }));

    expect(await screen.findByText("確認済みにしました")).toBeTruthy();
    expect(calls.find((c) => c.url.endsWith("/confirmations"))?.body).toEqual({
      version: 5,
      comment: "特寸で対応可",
    });
  });

  it("コメントの無い確認済みは、履歴に「確認済み（コメントなし）」と出し、コメントの欄を出さない", async () => {
    routeEdits((call) =>
      call.url.endsWith("/detail")
        ? json(
            detail({
              field: {
                ...cell("i1", "od", { value: "114.30", judgement: "warn", confirmed: true }),
                auto_fixed_from: null,
                auto_fix_reason: null,
                confirmed_comment: null,
                confirmed_by_name: "山田 太郎",
                confirmed_at: "2026-11-12T01:22:00Z",
              },
              histories: [
                {
                  action_type: "confirm",
                  before_value: null,
                  after_value: null,
                  comment: null,
                  user_name: "山田 太郎",
                  created_at: "2026-11-12T01:22:00Z",
                },
              ],
            }),
          )
        : undefined,
    );
    renderView();
    await screen.findByRole("table");

    fireEvent.click(cellAt(1, 3));

    const history = await waitFor(() => {
      const element = document.querySelector('[data-id="S-04.E-22"]');
      expect(element?.textContent).toContain("確認済み（コメントなし）");
      return element as HTMLElement;
    });
    expect(history.textContent).toContain("2026-11-12 10:22 山田 太郎 ・ 確認済み（コメントなし）");
    expect(document.querySelector('[data-id="S-04.E-31"]')).toBeNull();
  });

  it("確認中でないと拒まれたら、その文言をトーストに出す", async () => {
    const message = "確定済みの版は変更できません。確定を解除してください";
    routeEdits((call) =>
      call.method === "PATCH"
        ? json({ error: { code: "E-STATE", message, details: [] } }, 409)
        : undefined,
    );
    renderView();
    await screen.findByRole("table");
    fireEvent.click(cellAt(1, 0));
    fireEvent.change(await screen.findByLabelText("値を直す"), { target: { value: "x" } });

    fireEvent.click(screen.getByRole("button", { name: "反映" }));

    expect(await screen.findByText(message)).toBeTruthy();
  });

  it("対象が無くなっていたら S-04 にとどまり、トーストを出して取り直す", async () => {
    const calls = routeEdits((call) =>
      call.method === "PATCH"
        ? json(
            {
              error: {
                code: "E-NOT-FOUND",
                message: "対象が見つかりません（削除された可能性があります）",
                details: [],
              },
            },
            404,
          )
        : undefined,
    );
    renderView();
    await screen.findByRole("table");
    fireEvent.click(cellAt(1, 0));
    fireEvent.change(await screen.findByLabelText("値を直す"), { target: { value: "x" } });

    fireEvent.click(screen.getByRole("button", { name: "反映" }));

    expect(
      await screen.findByText("対象が見つかりません（削除された可能性があります）"),
    ).toBeTruthy();
    expect(router.push).not.toHaveBeenCalled();
    await waitFor(() =>
      expect(calls.filter((c) => c.method === "GET" && c.url.endsWith("/items"))).toHaveLength(2),
    );
  });
});

describe("行の追加（E-14）と削除（E-15）", () => {
  it("行を追加すると末尾に出て、トーストを出す", async () => {
    const added = line("i4", 4);
    added.is_manually_added = true;
    added.source_label = "手入力（山田 太郎、2026-11-16 10:25）";
    const calls = routeEdits((call) =>
      call.method === "POST" && call.url.endsWith("/items")
        ? json({ line: added, unresolved_count: { warn: 6, check: 1 }, new_version: 6 }, 201)
        : undefined,
    );
    renderView();
    await screen.findByRole("table");

    fireEvent.click(screen.getByRole("button", { name: "＋ 行を追加" }));

    expect(await screen.findByText("行を追加しました")).toBeTruthy();
    expect(calls.find((c) => c.method === "POST")?.body).toEqual({ version: 5 });
    expect(cellAt(4, 11).textContent).toBe("手入力（山田 太郎、2026-11-16 10:25）");
    expect(within(document.querySelector('[data-id="S-04.E-03"]') as HTMLElement).getByText("7"));
  });

  it("行を削除すると表から消え、No を詰めて、トーストを出す", async () => {
    const calls = routeEdits((call) =>
      call.method === "DELETE"
        ? json({
            deleted_item_id: "i2",
            affected_fields: [],
            renumbered: [{ item_id: "i3", line_no: 2 }],
            unresolved_count: { warn: 1, check: 1 },
            new_version: 6,
          })
        : undefined,
    );
    renderView();
    await screen.findByRole("table");
    const row = within(screen.getByRole("table")).getAllByRole("row")[2];

    fireEvent.click(within(row).getByRole("button", { name: "削除" }));

    expect(await screen.findByText("行を削除しました（履歴に残ります）")).toBeTruthy();
    expect(calls.find((c) => c.method === "DELETE")?.url).toBe(
      "/api/v1/cases/c1/items/i2?version=5",
    );
    const rows = within(screen.getByRole("table")).getAllByRole("row");
    expect(rows.map((r) => within(r).queryAllByRole("cell")[0]?.textContent)).toEqual([
      undefined,
      "1",
      "2",
    ]);
  });

  it("確定済みなら編集の要素を出さない（R-12-5）", async () => {
    const data = items({
      latest_version: {
        version_no: 1,
        confirmed_at: "2026-11-12T01:30:00Z",
        confirmed_by_name: "山田 太郎",
      },
    });
    data.case.status = "確定済み";
    routeEdits(() => undefined, data);
    renderView();
    await screen.findByRole("table");
    fireEvent.click(cellAt(1, 3));
    await screen.findByText("No 1 ・ 外径 (mm)");

    expect(
      (screen.getByRole("button", { name: "＋ 行を追加" }) as HTMLButtonElement).disabled,
    ).toBe(true);
    expect(screen.queryByRole("button", { name: "削除" })).toBeNull();
    expect(screen.queryByLabelText("値を直す")).toBeNull();
    expect(screen.queryByRole("button", { name: "確認済みにする" })).toBeNull();
  });
});

// ---------------------------------------------------------------- Task 30: 確定・解除・Excel（API-21〜API-23）

function clearItems() {
  const data = items({ unresolved_count: { warn: 0, check: 0 } });
  data.lines = [line("i1", 1), line("i2", 2)];
  return data;
}

function confirmedItems() {
  const data = clearItems();
  data.case.status = "確定済み";
  return {
    ...data,
    latest_version: {
      version_no: 1,
      confirmed_at: "2026-11-12T01:30:00Z",
      confirmed_by_name: "山田 太郎",
    },
  };
}

describe("確定（E-08 → E-23）", () => {
  it("確認ダイアログで確定すると API-21 を呼び、確定済みの表示に切り替える", async () => {
    let confirmed = false;
    const calls = routeEdits((call) => {
      if (call.url.endsWith("/confirm")) {
        confirmed = true;
        return json({ case: { ...clearItems().case, status: "確定済み" }, version_no: 1 });
      }
      if (call.url.endsWith("/items") && call.method === "GET")
        return json(confirmed ? confirmedItems() : clearItems());
      return undefined;
    });
    renderView();
    await screen.findByRole("table");

    fireEvent.click(screen.getByRole("button", { name: "確定する" }));
    const dialog = await screen.findByRole("dialog");
    expect(within(dialog).getByText("確定しますか")).toBeTruthy();
    expect(
      within(dialog).getByText(
        "品目 2 行を v1 として確定します。確定した版は読み取り専用になり、Excel をダウンロードできるようになります",
      ),
    ).toBeTruthy();
    fireEvent.click(within(dialog).getByRole("button", { name: "確定する" }));

    expect(await screen.findByText("v1 として確定しました")).toBeTruthy();
    expect(calls.find((c) => c.url.endsWith("/confirm"))?.body).toEqual({ version: 5 });
    expect(
      await screen.findByText(
        "確定済みの版です（読み取り専用）。値・書類・案件情報を変えるには、確定を解除してください",
      ),
    ).toBeTruthy();
    expect(screen.getByText("確定版 v1 ・ 2026-11-12 10:30 山田 太郎")).toBeTruthy();
    expect(screen.queryByRole("button", { name: "確定する" })).toBeNull();
  });

  it("確定を拒まれたら、ダイアログを閉じて E-09 に文言を出す", async () => {
    const message = "書類が変更されたため、再実行が完了するまで確定できません";
    routeEdits(
      (call) =>
        call.url.endsWith("/confirm")
          ? json({ error: { code: "E-STATE", message, details: [] } }, 409)
          : undefined,
      clearItems(),
    );
    renderView();
    await screen.findByRole("table");
    fireEvent.click(screen.getByRole("button", { name: "確定する" }));
    fireEvent.click(
      within(await screen.findByRole("dialog")).getByRole("button", { name: "確定する" }),
    );

    await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
    expect(document.querySelector('[data-id="S-04.E-09"]')?.textContent).toBe(message);
  });
});

describe("確定済み（E-24, E-25 → E-29）", () => {
  it("確定済みでは解除と Excel のボタンを出し、確定まで残りを出さない", async () => {
    routeEdits(() => undefined, confirmedItems());
    renderView();
    await screen.findByRole("table");

    expect(screen.getByRole("button", { name: "確定を解除" })).toBeTruthy();
    expect(screen.getByRole("button", { name: "Excel をダウンロード" })).toBeTruthy();
    expect(document.querySelector('[data-id="S-04.E-03"]')).toBeNull();
  });

  it("解除の理由が空なら送らずに欄の直下に文言を出し、入れると API-22 を呼ぶ", async () => {
    let undone = false;
    const calls = routeEdits((call) => {
      if (call.url.endsWith("/unconfirm")) {
        undone = true;
        return json({ case: { ...clearItems().case } });
      }
      if (call.url.endsWith("/items") && call.method === "GET")
        return json(undone ? clearItems() : confirmedItems());
      return undefined;
    });
    renderView();
    await screen.findByRole("table");

    fireEvent.click(screen.getByRole("button", { name: "確定を解除" }));
    const dialog = await screen.findByRole("dialog");
    expect(within(dialog).getByText("確定を解除しますか")).toBeTruthy();
    expect(
      within(dialog).getByText(
        "状態が確認中に戻ります。これまでの版は残ります。解除する理由を入力してください",
      ),
    ).toBeTruthy();
    fireEvent.click(within(dialog).getByRole("button", { name: "解除する" }));
    expect(await within(dialog).findByText("理由を入力してください")).toBeTruthy();
    expect(calls.some((c) => c.url.endsWith("/unconfirm"))).toBe(false);

    fireEvent.change(
      within(dialog).getByPlaceholderText("例: 顧客から数量の訂正メールが届いたため"),
      {
        target: { value: "数量の訂正" },
      },
    );
    fireEvent.click(within(dialog).getByRole("button", { name: "解除する" }));

    expect(await screen.findByText("確定を解除しました")).toBeTruthy();
    expect(calls.find((c) => c.url.endsWith("/unconfirm"))?.body).toEqual({
      version: 5,
      reason: "数量の訂正",
    });
    expect(await screen.findByRole("button", { name: "確定する" })).toBeTruthy();
  });

  it("Excel をダウンロードすると、決まりどおりのファイル名で保存する（R-13-2）", async () => {
    const name = "EPC-A 社 配管_ItemList_v1.xlsx";
    routeEdits(
      (call) =>
        call.url.endsWith("/versions/latest/excel")
          ? new Response("xlsx", {
              status: 200,
              headers: {
                "Content-Disposition": `attachment; filename="ItemList_v1.xlsx"; filename*=UTF-8''${encodeURIComponent(name)}`,
              },
            })
          : undefined,
      confirmedItems(),
    );
    const saved: string[] = [];
    vi.stubGlobal(
      "URL",
      Object.assign(URL, { createObjectURL: () => "blob:x", revokeObjectURL: () => {} }),
    );
    const click = vi.spyOn(HTMLAnchorElement.prototype, "click").mockImplementation(function (
      this: HTMLAnchorElement,
    ) {
      saved.push(this.download);
    });
    renderView();
    await screen.findByRole("table");

    fireEvent.click(screen.getByRole("button", { name: "Excel をダウンロード" }));

    await waitFor(() => expect(saved).toEqual([name]));
    click.mockRestore();
  });

  it("Excel を作れなかったらトーストを出す", async () => {
    const message = "Excel を作れませんでした。もう一度お試しください";
    routeEdits(
      (call) =>
        call.url.endsWith("/versions/latest/excel")
          ? json({ error: { code: "E-INTERNAL", message, details: [] } }, 500)
          : undefined,
      confirmedItems(),
    );
    renderView();
    await screen.findByRole("table");

    fireEvent.click(screen.getByRole("button", { name: "Excel をダウンロード" }));

    expect(await screen.findByText(message)).toBeTruthy();
  });
});

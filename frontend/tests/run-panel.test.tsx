// S-03 実行の欄（04-screens.md S-03 E-12〜E-19、API-11〜API-13）。TC-042・TC-044 の画面の側。
import { act, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

const router = { push: vi.fn(), replace: vi.fn() };
vi.mock("next/navigation", () => ({ useRouter: () => router, usePathname: () => "/cases/c1" }));

import { CaseDetailView } from "@/components/case-detail/case-detail";
import { ToastProvider } from "@/components/toast";
import { FAILURE_REASONS, failureReason } from "@/lib/messages";

function json(body: unknown, status = 200) {
  return new Response(JSON.stringify(body), { status });
}

const summary = (over: Record<string, unknown> = {}) => ({
  id: "c1",
  name: "EPC-A 社 配管",
  received_date: "2026-11-10",
  due_date: "2026-11-13",
  status: "未実行",
  no_items: false,
  latest_version_no: null,
  elapsed_minutes: 0,
  deadline_badge: null,
  version: 3,
  needs_rerun: false,
  ...over,
});

const run = (over: Record<string, unknown> = {}) => ({
  id: "run_20261115_100000_ab12",
  status: "実行中",
  phase: "読み込み",
  docs_done: 0,
  docs_total: 2,
  line_count: 0,
  warn_count: 0,
  check_count: 0,
  auto_fixed_count: 0,
  refine_rounds: 0,
  failure_code: null,
  failure_detail: null,
  started_at: "2026-11-15T01:00:00Z",
  finished_at: null,
  ...over,
});

const DOCUMENT = {
  id: "d1",
  file_name: "Item.xlsx",
  kind: "xlsx",
  parent_document_id: null,
  size_bytes: 1000,
  page_count: null,
  is_scanned: false,
  read_status: "未読込",
  skip_reason: null,
};

function detail(caseOver: Record<string, unknown> = {}, currentRun: unknown = null) {
  return {
    case: summary(caseOver),
    documents: [DOCUMENT],
    current_run: currentRun,
    runs: currentRun ? [currentRun] : [],
    customer_names: [],
    versions: [],
  };
}

const q = (id: string) => document.querySelector(`[data-id="${id}"]`) as HTMLElement | null;

function calls(fetchMock: ReturnType<typeof vi.fn>, method: string) {
  return fetchMock.mock.calls.filter(
    ([, init]) => ((init as RequestInit)?.method ?? "GET") === method,
  );
}

function renderView() {
  return render(
    <ToastProvider>
      <CaseDetailView caseId="c1" />
    </ToastProvider>,
  );
}

beforeEach(() => {
  router.push.mockReset();
  router.replace.mockReset();
});
afterEach(() => {
  vi.unstubAllGlobals();
  vi.useRealTimers();
});

describe("S-03 実行の欄", () => {
  it("未実行で「実行する」を押すと API-11 を呼び、段階と件数を出す", async () => {
    const fetchMock = vi
      .fn()
      .mockResolvedValueOnce(json(detail()))
      .mockResolvedValueOnce(
        json(
          { run_id: "run_20261115_100000_ab12", case: summary({ status: "実行中", version: 4 }) },
          202,
        ),
      )
      .mockResolvedValue(json(detail({ status: "実行中", version: 4 }, run())));
    vi.stubGlobal("fetch", fetchMock);
    renderView();
    await waitFor(() => expect(q("S-03.E-12")?.textContent).toBe("実行する"));

    fireEvent.click(q("S-03.E-12")!);

    await waitFor(() => expect(q("S-03.E-14")?.textContent).toBe("書類 0/2 を読み込み中"));
    const [url, init] = calls(fetchMock, "POST")[0];
    expect(url).toBe("/api/v1/cases/c1/runs");
    expect(JSON.parse((init as RequestInit).body as string)).toEqual({
      version: 3,
      discard_edits: false,
    });
    expect(q("S-03.E-14")?.getAttribute("aria-live")).toBe("polite");
    expect(q("S-03.E-15")?.textContent).toBe("中止");
  });

  it("実行中は 2 秒ごとに API-12 を取り、完了したら結果の数と「確認へ進む」を出す", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    const fetchMock = vi
      .fn()
      .mockResolvedValueOnce(json(detail({ status: "実行中" }, run())))
      .mockResolvedValueOnce(
        json({ case_status: "実行中", run: run({ phase: "抽出", line_count: 12 }), version: 4 }),
      )
      .mockResolvedValueOnce(
        json({
          case_status: "確認中",
          run: run({ status: "成功", phase: "完了", line_count: 12, warn_count: 2 }),
          version: 5,
        }),
      )
      .mockResolvedValue(
        json(
          detail(
            { status: "確認中", version: 5 },
            run({ status: "成功", phase: "完了", line_count: 12, warn_count: 2, check_count: 1 }),
          ),
        ),
      );
    vi.stubGlobal("fetch", fetchMock);
    renderView();
    await waitFor(() => expect(q("S-03.E-14")).toBeTruthy());

    await act(async () => {
      await vi.advanceTimersByTimeAsync(2000);
    });
    await waitFor(() => expect(q("S-03.E-14")?.textContent).toBe("抽出 12 行"));
    await act(async () => {
      await vi.advanceTimersByTimeAsync(2000);
    });

    await waitFor(() => expect(q("S-03.E-18")?.textContent).toBe("確認へ進む"));
    expect(q("S-03.E-17")?.textContent).toContain("12");
    expect(fetchMock.mock.calls[1][0]).toBe("/api/v1/cases/c1/execution-status");
  });

  it("確認中の「再実行」は E-19 を開き、キャンセルでは何も呼ばない（AC-08-3）", async () => {
    const fetchMock = vi
      .fn()
      .mockResolvedValue(
        json(detail({ status: "確認中" }, run({ status: "成功", phase: "完了" }))),
      );
    vi.stubGlobal("fetch", fetchMock);
    renderView();
    await waitFor(() => expect(q("S-03.E-12")?.textContent).toBe("再実行"));

    fireEvent.click(q("S-03.E-12")!);
    const dialog = q("S-03.E-19")!;
    expect(dialog.textContent).toContain("再実行しますか");
    expect(dialog.textContent).toContain(
      "再実行すると手修正の内容が破棄されます。エージェントは書類一式を最初から読み直します",
    );
    fireEvent.click(screen.getByRole("button", { name: "キャンセル" }));

    await waitFor(() => expect(q("S-03.E-19")).toBeNull());
    expect(calls(fetchMock, "POST")).toHaveLength(0);
  });

  it("E-19 の「再実行する」は discard_edits: true で API-11 を呼ぶ", async () => {
    const fetchMock = vi
      .fn()
      .mockResolvedValueOnce(
        json(detail({ status: "確認中" }, run({ status: "成功", phase: "完了" }))),
      )
      .mockResolvedValueOnce(json({ run_id: "run_x", case: summary({ status: "実行中" }) }, 202))
      .mockResolvedValue(json(detail({ status: "実行中" }, run())));
    vi.stubGlobal("fetch", fetchMock);
    renderView();
    await waitFor(() => expect(q("S-03.E-12")).toBeTruthy());

    fireEvent.click(q("S-03.E-12")!);
    fireEvent.click(screen.getByRole("button", { name: "再実行する" }));

    await waitFor(() => expect(calls(fetchMock, "POST")).toHaveLength(1));
    const body = JSON.parse((calls(fetchMock, "POST")[0][1] as RequestInit).body as string);
    expect(body).toEqual({ version: 3, discard_edits: true });
  });

  it("同時実行の上限はトーストで知らせ、状態は変えない", async () => {
    const fetchMock = vi
      .fn()
      .mockResolvedValueOnce(json(detail()))
      .mockResolvedValueOnce(
        json(
          {
            error: {
              code: "E-RUN-LIMIT",
              message:
                "同時に実行できるのは 3 案件までです。ほかの案件の実行が終わってから始めてください",
              details: [],
            },
          },
          409,
        ),
      );
    vi.stubGlobal("fetch", fetchMock);
    renderView();
    await waitFor(() => expect(q("S-03.E-12")).toBeTruthy());

    fireEvent.click(q("S-03.E-12")!);

    expect(
      await screen.findByText(
        "同時に実行できるのは 3 案件までです。ほかの案件の実行が終わってから始めてください",
      ),
    ).toBeTruthy();
    expect(q("S-03.E-12")?.textContent).toBe("実行する");
  });

  it("「中止」は API-13 を呼び、失敗（利用者が中止）を出す", async () => {
    const cancelled = run({
      status: "失敗",
      failure_code: "CANCELLED",
      finished_at: "2026-11-15T01:01:00Z",
    });
    const fetchMock = vi
      .fn()
      .mockResolvedValueOnce(json(detail({ status: "実行中" }, run())))
      .mockResolvedValueOnce(json({ case: summary({ status: "失敗" }), run: cancelled }))
      .mockResolvedValue(json(detail({ status: "失敗" }, cancelled)));
    vi.stubGlobal("fetch", fetchMock);
    renderView();
    await waitFor(() => expect(q("S-03.E-15")).toBeTruthy());

    fireEvent.click(q("S-03.E-15")!);

    await waitFor(() => expect(q("S-03.E-16")?.textContent).toContain("利用者が中止"));
    expect(calls(fetchMock, "POST")[0][0]).toBe("/api/v1/cases/c1/runs/current/cancel");
    expect(q("S-03.E-12")?.textContent).toBe("再実行");
  });

  it("伏せ字の失敗は「機密情報を伏せられなかったため…」と出す（R-18-6）", () => {
    expect(failureReason("MASKING_FAILED", null)).toBe(
      "機密情報を伏せられなかったため、実行を止めました。もう一度実行してください",
    );
  });

  it.each(Object.keys(FAILURE_REASONS))("失敗の理由 %s を 04 の文言どおりに出す", async (code) => {
    const failed = run({ status: "失敗", failure_code: code, failure_detail: "broken.pdf" });
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(json(detail({ status: "失敗" }, failed))));
    renderView();

    await waitFor(() => expect(q("S-03.E-16")).toBeTruthy());

    const expected = failureReason(code as keyof typeof FAILURE_REASONS, "broken.pdf");
    expect(q("S-03.E-16")?.textContent).toContain(expected);
  });
});

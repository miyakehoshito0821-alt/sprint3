// S-03 案件詳細のうち、案件情報と書類の欄（04-screens.md S-03、API-06・API-08〜API-10）
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

const router = { push: vi.fn(), replace: vi.fn() };
vi.mock("next/navigation", () => ({ useRouter: () => router, usePathname: () => "/cases/c1" }));

import { CaseDetailView } from "@/components/case-detail/case-detail";
import { ToastProvider } from "@/components/toast";

function json(body: unknown, status = 200) {
  return new Response(JSON.stringify(body), { status });
}

function detail(over: Record<string, unknown> = {}, caseOver: Record<string, unknown> = {}) {
  return {
    case: {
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
      ...caseOver,
    },
    documents: [
      {
        id: "d1",
        file_name: "RFQ.eml",
        kind: "eml",
        parent_document_id: null,
        size_bytes: 1258291,
        page_count: null,
        is_scanned: false,
        read_status: "読込済",
        skip_reason: null,
      },
      {
        id: "d2",
        file_name: "Item.xlsx",
        kind: "xlsx",
        parent_document_id: "d1",
        size_bytes: 86016,
        page_count: null,
        is_scanned: false,
        read_status: "読込済",
        skip_reason: null,
      },
      {
        id: "d3",
        file_name: "Scan.pdf",
        kind: "pdf",
        parent_document_id: null,
        size_bytes: 7130317,
        page_count: 3,
        is_scanned: true,
        read_status: "読込失敗",
        skip_reason: null,
      },
      {
        id: "d4",
        file_name: "Letter.docx",
        kind: "attachment_unsupported",
        parent_document_id: "d1",
        size_bytes: 40960,
        page_count: null,
        is_scanned: false,
        read_status: "スキップ",
        skip_reason: "対応しない形式の添付",
      },
    ],
    current_run: null,
    runs: [],
    customer_names: ["EPC-A 株式会社", "Nihon Plant"],
    versions: [],
    ...over,
  };
}

function renderView() {
  return render(
    <ToastProvider>
      <CaseDetailView caseId="c1" />
    </ToastProvider>,
  );
}

const q = (id: string) => document.querySelector(`[data-id="${id}"]`);
const qa = (id: string) => [...document.querySelectorAll(`[data-id="${id}"]`)];

beforeEach(() => {
  router.push.mockReset();
  router.replace.mockReset();
});
afterEach(() => vi.unstubAllGlobals());

describe("S-03 案件詳細: 案件情報と書類", () => {
  it("読み込み中は E-26、取得したら見出し・状態・書類の表を出す", async () => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(json(detail())));
    renderView();
    expect(q("S-03.E-26")?.textContent).toBe("読み込み中…");
    await waitFor(() => expect(q("S-03.E-25")?.textContent).toBe("EPC-A 社 配管"));
    expect(q("S-03.E-05")?.textContent).toBe("未実行");
    const rows = [...document.querySelectorAll('[data-id="S-03.E-08"] tbody tr')].map((tr) =>
      [...tr.querySelectorAll("td")].slice(0, 4).map((td) => td.textContent),
    );
    expect(rows).toEqual([
      ["RFQ.eml", ".eml", "1.2 MB", "読込済"],
      ["Item.xlsx", ".xlsx（.eml の添付）", "84 KB", "読込済"],
      ["Scan.pdf", ".pdf（スキャン）", "6.8 MB", "開けません"],
      ["Letter.docx", ".docx（.eml の添付）", "40 KB", "スキップ（対応しない形式の添付）"],
    ]);
  });

  it("添付の行には「外す」を出さない（.eml を外すと一緒に外れる）", async () => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(json(detail())));
    renderView();
    await waitFor(() => expect(q("S-03.E-25")).not.toBeNull());
    expect(qa("S-03.E-09")).toHaveLength(2);
  });

  it("書類が 0 件なら「書類はまだありません」", async () => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(json(detail({ documents: [] }))));
    renderView();
    await waitFor(() => expect(screen.getByText("書類はまだありません")).toBeTruthy());
  });

  it("受領日を変えると回答期限をその場で計算し直し、保存で API-08 を呼んでトーストを出す", async () => {
    const fetchMock = vi
      .fn()
      .mockResolvedValueOnce(json(detail()))
      .mockResolvedValueOnce(json({ case: { ...detail().case, version: 4 } }))
      .mockResolvedValueOnce(json(detail({}, { version: 4, received_date: "2026-11-13" })));
    vi.stubGlobal("fetch", fetchMock);
    renderView();
    await waitFor(() => expect(q("S-03.E-25")).not.toBeNull());
    fireEvent.change(screen.getByLabelText("受領日"), { target: { value: "2026-11-13" } });
    expect(q("S-03.E-04")?.textContent).toBe("2026-11-18");
    fireEvent.click(screen.getByRole("button", { name: "変更を保存" }));
    await waitFor(() => expect(screen.getByText("案件情報を保存しました")).toBeTruthy());
    const [url, init] = fetchMock.mock.calls[1];
    expect(url).toBe("/api/v1/cases/c1");
    expect(init.method).toBe("PATCH");
    expect(JSON.parse(init.body)).toEqual({
      version: 3,
      name: "EPC-A 社 配管",
      received_date: "2026-11-13",
      customer_names: ["EPC-A 株式会社", "Nihon Plant"],
    });
  });

  it("顧客名は 1 行に 1 社で出し、変えて保存すると API-08 に送る（E-27）", async () => {
    const fetchMock = vi
      .fn()
      .mockResolvedValueOnce(json(detail()))
      .mockResolvedValueOnce(json({ case: { ...detail().case, version: 4 } }))
      .mockResolvedValueOnce(json(detail({}, { version: 4 })));
    vi.stubGlobal("fetch", fetchMock);
    renderView();
    await waitFor(() => expect(q("S-03.E-25")).not.toBeNull());
    const field = q("S-03.E-27") as HTMLTextAreaElement;
    expect(field.value).toBe("EPC-A 株式会社\nNihon Plant");

    fireEvent.change(field, { target: { value: "Nihon Plant\n \nK-Trading" } });
    fireEvent.click(screen.getByRole("button", { name: "変更を保存" }));

    await waitFor(() => expect(screen.getByText("案件情報を保存しました")).toBeTruthy());
    expect(JSON.parse(fetchMock.mock.calls[1][1].body).customer_names).toEqual([
      "Nihon Plant",
      "K-Trading",
    ]);
  });

  it("顧客名が規則に反すると E-28 に文言を出し、案件名の E-24 には出さない", async () => {
    const message = "顧客名は 1 社 100 文字までです";
    vi.stubGlobal(
      "fetch",
      vi
        .fn()
        .mockResolvedValueOnce(json(detail()))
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
    renderView();
    await waitFor(() => expect(q("S-03.E-25")).not.toBeNull());
    fireEvent.click(screen.getByRole("button", { name: "変更を保存" }));

    await waitFor(() => expect(q("S-03.E-28")?.textContent).toBe(message));
    expect(q("S-03.E-24")).toBeNull();
  });

  it("保存が規則に反すると E-24 に文言を出す", async () => {
    vi.stubGlobal(
      "fetch",
      vi
        .fn()
        .mockResolvedValueOnce(json(detail()))
        .mockResolvedValueOnce(
          json(
            { error: { code: "E-VALIDATION", message: "案件名を入力してください", details: [] } },
            400,
          ),
        ),
    );
    renderView();
    await waitFor(() => expect(q("S-03.E-25")).not.toBeNull());
    fireEvent.change(screen.getByLabelText("案件名"), { target: { value: "" } });
    fireEvent.click(screen.getByRole("button", { name: "変更を保存" }));
    await waitFor(() => expect(q("S-03.E-24")?.textContent).toBe("案件名を入力してください"));
  });

  it.each([
    ["実行中", "実行中は変更できません"],
    ["確定済み", "確定済みの案件は、確定を解除すると変更できます"],
  ])("%s の案件は案件情報と書類を変えられず、理由を出す", async (status, reason) => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(json(detail({}, { status }))));
    renderView();
    await waitFor(() => expect(q("S-03.E-25")).not.toBeNull());
    expect((q("S-03.E-02") as HTMLInputElement).disabled).toBe(true);
    expect((q("S-03.E-27") as HTMLTextAreaElement).disabled).toBe(true);
    expect((q("S-03.E-06") as HTMLButtonElement).disabled).toBe(true);
    expect(screen.getByText(reason)).toBeTruthy();
    expect(qa("S-03.E-09").every((b) => (b as HTMLButtonElement).disabled)).toBe(true);
  });

  it("書類を選ぶと受け付けたものだけ API-09 で上げ、受け付けないものは E-10 に出す", async () => {
    const fetchMock = vi
      .fn()
      .mockResolvedValueOnce(json(detail({ documents: [] })))
      .mockResolvedValueOnce(json({ documents: [], case: { ...detail().case, version: 4 } }, 201))
      .mockResolvedValueOnce(json(detail()));
    vi.stubGlobal("fetch", fetchMock);
    renderView();
    await waitFor(() => expect(q("S-03.E-25")).not.toBeNull());
    const input = document.querySelector(
      '[data-id="S-03.E-07"] input[type=file]',
    ) as HTMLInputElement;
    fireEvent.change(input, {
      target: { files: [new File(["%PDF"], "ok.pdf"), new File(["x"], "bad.xls")] },
    });
    await waitFor(() =>
      expect(q("S-03.E-10")?.textContent).toBe(
        "対応していない形式です（.xlsx / .pdf / .eml のみ）: bad.xls",
      ),
    );
    await waitFor(() => expect(fetchMock).toHaveBeenCalledTimes(3));
    const form = fetchMock.mock.calls[1][1].body as FormData;
    expect(form.getAll("files").map((f) => (f as File).name)).toEqual(["ok.pdf"]);
    expect(form.get("version")).toBe("3");
  });

  it("書類が変更されたら E-11 を出す", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue(json(detail({}, { status: "確認中", needs_rerun: true }))),
    );
    renderView();
    await waitFor(() =>
      expect(q("S-03.E-11")?.textContent).toBe(
        "書類が変更されたため再実行が必要です。再実行が完了するまで確定できません",
      ),
    );
  });

  it("書類を外すと API-10 を呼び、一覧を取り直す", async () => {
    const fetchMock = vi
      .fn()
      .mockResolvedValueOnce(json(detail()))
      .mockResolvedValueOnce(json({ case: { ...detail().case, version: 4 } }))
      .mockResolvedValueOnce(json(detail({ documents: [] })));
    vi.stubGlobal("fetch", fetchMock);
    renderView();
    await waitFor(() => expect(q("S-03.E-25")).not.toBeNull());
    fireEvent.click(qa("S-03.E-09")[0]);
    await waitFor(() => expect(screen.getByText("書類はまだありません")).toBeTruthy());
    expect(fetchMock.mock.calls[1][0]).toBe("/api/v1/cases/c1/documents/d1?version=3");
    expect(fetchMock.mock.calls[1][1].method).toBe("DELETE");
  });

  it("取得に失敗したら S-02 へ戻り、トースト「案件を読み込めませんでした」", async () => {
    vi.stubGlobal(
      "fetch",
      vi
        .fn()
        .mockResolvedValue(json({ error: { code: "E-INTERNAL", message: "x", details: [] } }, 500)),
    );
    renderView();
    await waitFor(() => expect(router.push).toHaveBeenCalledWith("/cases"));
    expect(screen.getByText("案件を読み込めませんでした")).toBeTruthy();
  });
});

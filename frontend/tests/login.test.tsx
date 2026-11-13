// S-01 ログイン（04-screens.md S-01、API-01）。fetch は API との境目で差し替える。
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

const push = vi.fn();
let search = new URLSearchParams();
vi.mock("next/navigation", () => ({
  useRouter: () => ({ push, replace: push }),
  useSearchParams: () => search,
}));

import { LoginForm } from "@/components/login/login-form";

function respond(status: number, body: unknown) {
  return vi.fn().mockResolvedValue(new Response(JSON.stringify(body), { status }));
}

function fill(user: string, pass: string) {
  fireEvent.change(screen.getByLabelText("ユーザー名"), { target: { value: user } });
  fireEvent.change(screen.getByLabelText("パスワード"), { target: { value: pass } });
  fireEvent.click(screen.getByRole("button", { name: "ログイン" }));
}

beforeEach(() => {
  push.mockReset();
  search = new URLSearchParams();
});
afterEach(() => vi.unstubAllGlobals());

describe("S-01 ログイン", () => {
  it("要素に data-id があり、初期はフォームだけ（E-04・E-06 は出さない）", () => {
    const { container } = render(<LoginForm />);
    for (const id of ["S-01.E-01", "S-01.E-02", "S-01.E-03", "S-01.E-05", "S-01.E-07"]) {
      expect(container.querySelector(`[data-id="${id}"]`)).not.toBeNull();
    }
    expect(container.querySelector('[data-id="S-01.E-04"]')).toBeNull();
    expect(container.querySelector('[data-id="S-01.E-06"]')).toBeNull();
  });

  it("成功すると API-01 を呼んで S-02 に移る", async () => {
    const fetchMock = respond(200, { user: { id: "u", display_name: "山田" }, expires_at: "x" });
    vi.stubGlobal("fetch", fetchMock);
    render(<LoginForm />);
    fill("yamada", "pw");
    await waitFor(() => expect(push).toHaveBeenCalledWith("/cases"));
    const [url, init] = fetchMock.mock.calls[0];
    expect(url).toBe("/api/v1/sessions");
    expect(init.method).toBe("POST");
    expect(JSON.parse(init.body)).toEqual({ login_name: "yamada", password: "pw" });
  });

  it("認証に失敗すると E-04 に文言を出し、入力値は残す", async () => {
    vi.stubGlobal(
      "fetch",
      respond(401, {
        error: {
          code: "E-LOGIN-FAILED",
          message: "ユーザー名またはパスワードが違います",
          details: [],
        },
      }),
    );
    const { container } = render(<LoginForm />);
    fill("yamada", "wrong");
    await waitFor(() =>
      expect(container.querySelector('[data-id="S-01.E-04"]')?.textContent).toBe(
        "ユーザー名またはパスワードが違います",
      ),
    );
    expect((screen.getByLabelText("ユーザー名") as HTMLInputElement).value).toBe("yamada");
    expect(push).not.toHaveBeenCalled();
  });

  it("空のまま送ると E-04 の位置に「ユーザー名とパスワードを入力してください」", async () => {
    const fetchMock = vi.fn();
    vi.stubGlobal("fetch", fetchMock);
    const { container } = render(<LoginForm />);
    fill("", "");
    await waitFor(() =>
      expect(container.querySelector('[data-id="S-01.E-04"]')?.textContent).toBe(
        "ユーザー名とパスワードを入力してください",
      ),
    );
    expect(fetchMock).not.toHaveBeenCalled();
  });

  it("応答待ちのあいだは E-03 を押せない", async () => {
    let resolve: (r: Response) => void = () => {};
    vi.stubGlobal(
      "fetch",
      vi.fn(() => new Promise<Response>((r) => (resolve = r))),
    );
    render(<LoginForm />);
    fill("yamada", "pw");
    await waitFor(() =>
      expect((screen.getByRole("button", { name: "ログイン" }) as HTMLButtonElement).disabled).toBe(
        true,
      ),
    );
    resolve(
      new Response(JSON.stringify({ user: { id: "u", display_name: "x" }, expires_at: "x" })),
    );
  });

  it("期限切れで戻されたときは E-06 を出す", () => {
    search = new URLSearchParams("expired=1");
    const { container } = render(<LoginForm />);
    expect(container.querySelector('[data-id="S-01.E-06"]')?.textContent).toBe(
      "ログインの有効期間（8 時間）が切れました。もう一度ログインしてください",
    );
  });
});

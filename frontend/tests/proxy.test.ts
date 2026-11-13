// 08-infrastructure.md §3: frontend のサーバーの処理は /api/* を BACKEND_INTERNAL_URL に中継するだけ。
import { createServer, type IncomingMessage, type Server } from "node:http";
import type { AddressInfo } from "node:net";
import { afterAll, beforeAll, describe, expect, it } from "vitest";

import { proxyToBackend } from "@/lib/proxy";

type Seen = { method?: string; url?: string; headers: IncomingMessage["headers"]; body: string };
let server: Server;
let seen: Seen;
let backendUrl: string;

beforeAll(async () => {
  server = createServer((req, res) => {
    const chunks: Buffer[] = [];
    req.on("data", (c: Buffer) => chunks.push(c));
    req.on("end", () => {
      seen = {
        method: req.method,
        url: req.url,
        headers: req.headers,
        body: Buffer.concat(chunks).toString(),
      };
      res.setHeader("set-cookie", "session=abc; HttpOnly; Path=/");
      res.setHeader("content-type", "application/json");
      res.statusCode = 409;
      res.end(JSON.stringify({ error: { code: "E-STALE" } }));
    });
  });
  await new Promise<void>((r) => server.listen(0, "127.0.0.1", r));
  backendUrl = `http://127.0.0.1:${(server.address() as AddressInfo).port}`;
});

afterAll(() => new Promise<void>((r) => server.close(() => r())));

describe("proxyToBackend", () => {
  it("パス・クエリ・メソッド・本文・Cookie・Origin をそのまま backend に渡す", async () => {
    const request = new Request("http://localhost:3000/api/v1/cases/x?status=done", {
      method: "PATCH",
      headers: {
        cookie: "session=s1",
        origin: "http://localhost:3000",
        "content-type": "application/json",
      },
      body: JSON.stringify({ name: "案件" }),
    });
    await proxyToBackend(request, backendUrl);
    expect(seen.method).toBe("PATCH");
    expect(seen.url).toBe("/api/v1/cases/x?status=done");
    expect(seen.headers.cookie).toBe("session=s1");
    expect(seen.headers.origin).toBe("http://localhost:3000");
    expect(JSON.parse(seen.body)).toEqual({ name: "案件" });
  });

  it("backend の状態コード・本文・Set-Cookie をそのまま返す", async () => {
    const response = await proxyToBackend(
      new Request("http://localhost:3000/api/v1/cases"),
      backendUrl,
    );
    expect(response.status).toBe(409);
    expect(response.headers.get("set-cookie")).toContain("session=abc");
    expect(await response.json()).toEqual({ error: { code: "E-STALE" } });
  });

  it("中継先は設定の backend だけで、要求の Host には向かない", async () => {
    await proxyToBackend(
      new Request("http://evil.example/api/v1/cases", { headers: { host: "evil.example" } }),
      backendUrl,
    );
    expect(seen.headers.host).toBe(new URL(backendUrl).host);
  });
});

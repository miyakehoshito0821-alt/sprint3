// 08-infrastructure.md §3: /api/* を BACKEND_INTERNAL_URL に中継するだけ。外の宛先を持たない。
// ブラウザから見て同じオリジンにする（07-api-ipo.md 冒頭）。

const HOP_BY_HOP = ["host", "connection", "content-length", "keep-alive", "transfer-encoding"];

export async function proxyToBackend(request: Request, backendUrl: string): Promise<Response> {
  const incoming = new URL(request.url);
  const target = new URL(incoming.pathname + incoming.search, backendUrl);

  const headers = new Headers(request.headers);
  for (const name of HOP_BY_HOP) headers.delete(name);

  const hasBody = request.method !== "GET" && request.method !== "HEAD";
  const upstream = await fetch(target, {
    method: request.method,
    headers,
    body: hasBody ? request.body : undefined,
    redirect: "manual",
    // 本文をストリームのまま渡す（書類のアップロード）
    ...(hasBody ? { duplex: "half" } : {}),
  } as RequestInit);

  const responseHeaders = new Headers(upstream.headers);
  responseHeaders.delete("content-encoding");
  responseHeaders.delete("content-length");
  return new Response(upstream.body, { status: upstream.status, headers: responseHeaders });
}

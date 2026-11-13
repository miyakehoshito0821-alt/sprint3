import { proxyToBackend } from "@/lib/proxy";

function backendUrl(): string {
  const url = process.env.BACKEND_INTERNAL_URL;
  if (!url) throw new Error("BACKEND_INTERNAL_URL がありません");
  return url;
}

async function handle(request: Request): Promise<Response> {
  return proxyToBackend(request, backendUrl());
}

export { handle as DELETE, handle as GET, handle as PATCH, handle as POST, handle as PUT };

import { vi } from "vitest";

export type RouteHandler = (init: RequestInit | undefined) => { status?: number; body: unknown };

export const ownerUser = {
  id: "user-1",
  company_id: "company-1",
  name: "Dona Ana",
  email: "ana@example.com",
  role: "owner",
  created_at: "2026-07-23T00:00:00Z",
};

/** `fetch` falso que responde por "MÉTODO caminho" (caminho sem o prefixo /api/v1). */
export function stubFetchRoutes(routes: Record<string, RouteHandler>) {
  const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    const url = new URL(String(input));
    const path = url.pathname.replace(/^\/api\/v1/, "");
    const key = `${(init?.method ?? "GET").toUpperCase()} ${path}`;
    const handler = routes[key] ?? (key === "GET /auth/me" ? () => ({ body: ownerUser }) : null);
    if (!handler) {
      return new Response(JSON.stringify({ detail: `rota não mockada: ${key}` }), { status: 404 });
    }
    const { status = 200, body } = handler(init);
    return new Response(JSON.stringify(body), {
      status,
      headers: { "Content-Type": "application/json" },
    });
  });
  vi.stubGlobal("fetch", fetchMock);
  return fetchMock;
}

import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { clearAccessToken, getAccessToken, saveAccessToken } from "../../../auth/session";
import { apiRequest } from "../../../api/client";

describe("cliente HTTP", () => {
  beforeEach(() => {
    clearAccessToken();
    vi.restoreAllMocks();
  });

  afterEach(() => vi.unstubAllGlobals());

  it("envia o bearer token nas rotas autenticadas", async () => {
    saveAccessToken("segredo");
    const fetchMock = vi.fn().mockResolvedValue(
      new Response(JSON.stringify({ ok: true }), {
        status: 200,
        headers: { "Content-Type": "application/json" },
      }),
    );
    vi.stubGlobal("fetch", fetchMock);

    await apiRequest("/auth/me");

    const request = fetchMock.mock.calls[0][1] as RequestInit;
    expect(new Headers(request.headers).get("Authorization")).toBe("Bearer segredo");
  });

  it("remove uma sessão rejeitada e preserva a mensagem do backend", async () => {
    saveAccessToken("expirado");
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue(
        new Response(JSON.stringify({ detail: "Token inválido." }), {
          status: 401,
          headers: { "Content-Type": "application/json" },
        }),
      ),
    );

    await expect(apiRequest("/auth/me")).rejects.toEqual(
      expect.objectContaining({ status: 401, message: "Token inválido." }),
    );
    expect(getAccessToken()).toBeNull();
  });

  it("traduz os detalhes de validação 422", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue(
        new Response(
          JSON.stringify({
            detail: [{ loc: ["body", "email"], msg: "value is not a valid email" }],
          }),
          { status: 422, headers: { "Content-Type": "application/json" } },
        ),
      ),
    );

    await expect(apiRequest("/auth/signup", {}, false)).rejects.toThrow(
      "email: value is not a valid email",
    );
  });
});

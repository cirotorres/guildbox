import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { saveAccessToken } from "../../../auth/session";
import { channelsApi } from "../../../api/channels";
import { companiesApi } from "../../../api/companies";

function response(body: unknown, status = 200) {
  return new Response(body === undefined ? null : JSON.stringify(body), {
    status,
    headers: { "Content-Type": "application/json" },
  });
}

describe("APIs da F2", () => {
  beforeEach(() => {
    sessionStorage.clear();
    saveAccessToken("token");
  });

  afterEach(() => {
    vi.restoreAllMocks();
    vi.unstubAllGlobals();
  });

  it("cadastra somente o tipo Instagram e o nome informado", async () => {
    const fetchMock = vi.fn().mockResolvedValue(
      response({
        id: "channel-1",
        company_id: "company-1",
        type: "instagram",
        name: "Instagram Centro",
        is_linked: false,
        is_active: false,
        created_at: "2026-07-23T00:00:00Z",
      }),
    );
    vi.stubGlobal("fetch", fetchMock);

    await channelsApi.create("Instagram Centro");

    expect(fetchMock).toHaveBeenCalledOnce();
    const [url, request] = fetchMock.mock.calls[0] as [string, RequestInit];
    expect(url).toMatch(/\/channels$/);
    expect(request.method).toBe("POST");
    expect(JSON.parse(String(request.body))).toEqual({
      type: "instagram",
      name: "Instagram Centro",
    });
  });

  it("edita status sem enviar campos não alterados", async () => {
    const fetchMock = vi.fn().mockResolvedValue(
      response({
        id: "channel-1",
        company_id: "company-1",
        type: "instagram",
        name: "Instagram",
        is_linked: false,
        is_active: true,
        created_at: "2026-07-23T00:00:00Z",
      }),
    );
    vi.stubGlobal("fetch", fetchMock);

    await channelsApi.update("channel-1", { is_active: true });

    const [url, request] = fetchMock.mock.calls[0] as [string, RequestInit];
    expect(url).toMatch(/\/channels\/channel-1$/);
    expect(request.method).toBe("PATCH");
    expect(JSON.parse(String(request.body))).toEqual({ is_active: true });
  });

  it("usa ações separadas para conectar, consultar saúde e desconectar", async () => {
    const fetchMock = vi
      .fn()
      .mockResolvedValueOnce(
        response({
          authorization_url: "https://zernio.test/oauth",
          connection_status: "pending",
        }),
      )
      .mockResolvedValueOnce(
        response({
          connection_status: "connected",
          health_status: "healthy",
          checked_at: "2026-07-23T00:00:00Z",
          needs_reconnect: false,
          can_post: true,
          can_fetch_analytics: true,
        }),
      )
      .mockResolvedValueOnce(response({ connection_status: "disconnected" }));
    vi.stubGlobal("fetch", fetchMock);

    await channelsApi.startConnection("channel-1");
    await channelsApi.refreshHealth("channel-1");
    await channelsApi.disconnect("channel-1");

    expect(fetchMock.mock.calls[0][0]).toMatch(/\/channels\/channel-1\/connection$/);
    expect(fetchMock.mock.calls[1][0]).toMatch(
      /\/channels\/channel-1\/connection\/health$/,
    );
    expect(fetchMock.mock.calls[2][0]).toMatch(
      /\/channels\/channel-1\/connection\/disconnect$/,
    );
    expect(
      JSON.parse(String((fetchMock.mock.calls[2][1] as RequestInit).body)),
    ).toEqual({ confirmation: "DESCONECTAR" });
  });

  it("cria e revoga convites pelos endpoints da Company", async () => {
    const fetchMock = vi
      .fn()
      .mockResolvedValueOnce(
        response({
          id: "invitation-1",
          email: "operador@example.com",
          status: "pending",
          expires_at: "2026-07-30T00:00:00Z",
          created_at: "2026-07-23T00:00:00Z",
        }),
      )
      .mockResolvedValueOnce(response(undefined, 204));
    vi.stubGlobal("fetch", fetchMock);

    await companiesApi.invite("operador@example.com");
    await companiesApi.revokeInvitation("invitation-1");

    expect(fetchMock).toHaveBeenCalledTimes(2);
    expect(fetchMock.mock.calls[0][0]).toMatch(/\/companies\/invitations$/);
    expect(fetchMock.mock.calls[1][0]).toMatch(
      /\/companies\/invitations\/invitation-1$/,
    );
    expect((fetchMock.mock.calls[1][1] as RequestInit).method).toBe("DELETE");
  });
});

import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { saveAccessToken } from "../../../auth/session";
import { conversationsApi } from "../../../api/conversations";

function response(body: unknown) {
  return new Response(JSON.stringify(body), {
    status: 200,
    headers: { "Content-Type": "application/json" },
  });
}

describe("API de Conversations", () => {
  beforeEach(() => {
    sessionStorage.clear();
    saveAccessToken("token");
  });

  afterEach(() => {
    vi.restoreAllMocks();
    vi.unstubAllGlobals();
  });

  it("envia somente filtros preenchidos", async () => {
    const fetchMock = vi.fn().mockResolvedValue(response([]));
    vi.stubGlobal("fetch", fetchMock);

    await conversationsApi.list({
      status: "waiting_human",
      channelId: "channel-1",
    });

    const url = String(fetchMock.mock.calls[0][0]);
    expect(url).toContain("conversation_status=waiting_human");
    expect(url).toContain("channel_id=channel-1");
    expect(url).not.toContain("customer_id");
  });

  it("limita o histórico ao máximo aceito pelo backend", async () => {
    const fetchMock = vi.fn().mockResolvedValue(response([]));
    vi.stubGlobal("fetch", fetchMock);

    await conversationsApi.listMessages("conversation-1");

    expect(fetchMock.mock.calls[0][0]).toMatch(
      /\/conversations\/conversation-1\/messages\?limit=200$/,
    );
  });

  it("persiste o motivo informado ao solicitar handoff", async () => {
    const fetchMock = vi.fn().mockResolvedValue(response({ id: "conversation-1" }));
    vi.stubGlobal("fetch", fetchMock);

    await conversationsApi.requestHandoff(
      "conversation-1",
      "Cliente solicitou uma pessoa.",
    );

    const request = fetchMock.mock.calls[0][1] as RequestInit;
    expect(request.method).toBe("POST");
    expect(JSON.parse(String(request.body))).toEqual({
      reason: "Cliente solicitou uma pessoa.",
    });
  });

  it("envia resposta humana com chave idempotente explícita", async () => {
    const fetchMock = vi.fn().mockResolvedValue(
      response({
        message: { id: "message-1" },
        job: { id: "job-1" },
        created: true,
      }),
    );
    vi.stubGlobal("fetch", fetchMock);

    await conversationsApi.reply(
      "conversation-1",
      "Vou verificar para você.",
      "25ea9d41-ca2d-41d6-8a56-a1bdf99ae972",
    );

    const [url, request] = fetchMock.mock.calls[0] as [string, RequestInit];
    expect(url).toMatch(/\/conversations\/conversation-1\/messages$/);
    expect(request.method).toBe("POST");
    expect(JSON.parse(String(request.body))).toEqual({
      content: "Vou verificar para você.",
      client_request_id: "25ea9d41-ca2d-41d6-8a56-a1bdf99ae972",
    });
  });

  it.each(["claim", "release", "resumeAi", "close", "reopen", "resetMemory"] as const)(
    "executa a ação %s por POST",
    async (action) => {
      const fetchMock = vi.fn().mockResolvedValue(response({ id: "conversation-1" }));
      vi.stubGlobal("fetch", fetchMock);

      await conversationsApi[action]("conversation-1");

      expect((fetchMock.mock.calls[0][1] as RequestInit).method).toBe("POST");
    },
  );
});

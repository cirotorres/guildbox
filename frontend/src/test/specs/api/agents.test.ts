import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { saveAccessToken } from "../../../auth/session";
import { agentsApi } from "../../../api/agents";
import { aiApi } from "../../../api/ai";

function response(body: unknown, status = 200) {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "Content-Type": "application/json" },
  });
}

describe("APIs da F3", () => {
  beforeEach(() => {
    sessionStorage.clear();
    saveAccessToken("token");
  });

  afterEach(() => {
    vi.restoreAllMocks();
    vi.unstubAllGlobals();
  });

  it("encapsula alterações do Operator em changes", async () => {
    const fetchMock = vi.fn().mockResolvedValue(
      response({
        id: "request-1",
        agent_id: "agent-1",
        status: "pending",
        proposed_changes: { name: "Consultora" },
      }),
    );
    vi.stubGlobal("fetch", fetchMock);

    await agentsApi.createChangeRequest("agent-1", { name: "Consultora" });

    const [url, request] = fetchMock.mock.calls[0] as [string, RequestInit];
    expect(url).toMatch(/\/agents\/agent-1\/change-requests$/);
    expect(JSON.parse(String(request.body))).toEqual({
      changes: { name: "Consultora" },
    });
  });

  it("envia a decisão de aprovação para o endpoint correto", async () => {
    const fetchMock = vi.fn().mockResolvedValue(
      response({ id: "request-1", status: "approved" }),
    );
    vi.stubGlobal("fetch", fetchMock);

    await agentsApi.reviewChangeRequest("request-1", "approve", "Revisado.");

    const [url, request] = fetchMock.mock.calls[0] as [string, RequestInit];
    expect(url).toMatch(/\/change-requests\/request-1\/approve$/);
    expect(JSON.parse(String(request.body))).toEqual({ note: "Revisado." });
  });

  it("Playground envia somente a mensagem e o ID do Agent na URL", async () => {
    const fetchMock = vi.fn().mockResolvedValue(
      response({
        answer: "Resposta",
        needs_human: false,
        sources: [],
        warnings: [],
        persisted: false,
        channel_message_sent: false,
      }),
    );
    vi.stubGlobal("fetch", fetchMock);

    await aiApi.playground("agent-1", "Pergunta de teste");

    const [url, request] = fetchMock.mock.calls[0] as [string, RequestInit];
    expect(url).toMatch(/\/ai\/agents\/agent-1\/playground$/);
    expect(JSON.parse(String(request.body))).toEqual({
      message: "Pergunta de teste",
    });
  });
});

import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { saveAccessToken } from "../../../auth/session";
import { outboxApi } from "../../../api/outbox";

function response(body: unknown) {
  return new Response(JSON.stringify(body), {
    status: 200,
    headers: { "Content-Type": "application/json" },
  });
}

describe("API operacional do outbox", () => {
  beforeEach(() => {
    sessionStorage.clear();
    saveAccessToken("token");
  });

  afterEach(() => {
    vi.restoreAllMocks();
    vi.unstubAllGlobals();
  });

  it("lista somente entregas com filtro de estado", async () => {
    const fetchMock = vi.fn().mockResolvedValue(response([]));
    vi.stubGlobal("fetch", fetchMock);

    await outboxApi.listDeliveries("dead_letter");

    // Paginação padrão do cliente desde 3e42d5d: 20 itens a partir do início.
    expect(fetchMock.mock.calls[0][0]).toMatch(
      /\/conversations\/outbox\/deliveries\?limit=20&offset=0&job_status=dead_letter$/,
    );
  });

  it("exige confirmação literal ao autorizar", async () => {
    const fetchMock = vi.fn().mockResolvedValue(response({ id: "job-1" }));
    vi.stubGlobal("fetch", fetchMock);

    await outboxApi.authorize("job-1");

    const request = fetchMock.mock.calls[0][1] as RequestInit;
    expect(request.method).toBe("POST");
    expect(JSON.parse(String(request.body))).toEqual({ confirm: true });
  });

  it("reprocessa dead-letter por POST sem payload", async () => {
    const fetchMock = vi.fn().mockResolvedValue(response({ id: "job-1" }));
    vi.stubGlobal("fetch", fetchMock);

    await outboxApi.requeue("job-1");

    const request = fetchMock.mock.calls[0][1] as RequestInit;
    expect(request.method).toBe("POST");
    expect(request.body).toBeUndefined();
  });
});

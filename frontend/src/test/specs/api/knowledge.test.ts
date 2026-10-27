import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { saveAccessToken } from "../../../auth/session";
import { documentsApi } from "../../../api/documents";
import { knowledgeApi } from "../../../api/knowledge";

function response(body: unknown, status = 200) {
  return new Response(body === undefined ? null : JSON.stringify(body), {
    status,
    headers: { "Content-Type": "application/json" },
  });
}

describe("APIs da F4", () => {
  beforeEach(() => {
    sessionStorage.clear();
    saveAccessToken("token");
  });

  afterEach(() => {
    vi.restoreAllMocks();
    vi.unstubAllGlobals();
  });

  it("lista conteúdo incluindo arquivados para permitir restauração", async () => {
    const fetchMock = vi.fn().mockResolvedValue(response([]));
    vi.stubGlobal("fetch", fetchMock);

    await knowledgeApi.listPolicies("base-1");

    expect(fetchMock.mock.calls[0][0]).toMatch(
      /\/knowledge\/bases\/base-1\/policies\?include_archived=true$/,
    );
  });

  it("lista e cria políticas", async () => {
    const fetchMock = vi
      .fn()
      .mockResolvedValueOnce(response({ id: "policy-1" }, 201))
      .mockResolvedValueOnce(response({ id: "policy-1" }));
    vi.stubGlobal("fetch", fetchMock);

    await knowledgeApi.createPolicy("base-1", {
      title: "Cancelamento",
      content: "Até 24h antes, sem custo.",
      category: "cancellation",
      priority: 10,
    });
    await knowledgeApi.updatePolicy("policy-1", { status: "archived" });

    expect(fetchMock.mock.calls[0][0]).toMatch(/\/knowledge\/bases\/base-1\/policies$/);
    expect(JSON.parse(String((fetchMock.mock.calls[0][1] as RequestInit).body))).toEqual({
      title: "Cancelamento",
      content: "Até 24h antes, sem custo.",
      category: "cancellation",
      priority: 10,
    });
    expect(fetchMock.mock.calls[1][0]).toMatch(/\/knowledge\/policies\/policy-1$/);
    expect((fetchMock.mock.calls[1][1] as RequestInit).method).toBe("PATCH");
  });

  it("move a marca de Base principal", async () => {
    const fetchMock = vi.fn().mockResolvedValue(response({ id: "base-2", is_primary: true }));
    vi.stubGlobal("fetch", fetchMock);

    await knowledgeApi.updateBase("base-2", { is_primary: true });

    expect(JSON.parse(String((fetchMock.mock.calls[0][1] as RequestInit).body))).toEqual({
      is_primary: true,
    });
  });

  it("consulta o template de onboarding pelo backend", async () => {
    const fetchMock = vi.fn().mockResolvedValue(
      response({
        code: "default_business_v2",
        version: 2,
        title: "Onboarding padrão",
        sections: [],
      }),
    );
    vi.stubGlobal("fetch", fetchMock);

    await knowledgeApi.getOnboardingTemplate();

    expect(fetchMock.mock.calls[0][0]).toMatch(
      /\/knowledge\/onboarding-templates\/default_business_v2$/,
    );
  });

  it("salva e publica um rascunho de onboarding", async () => {
    const fetchMock = vi
      .fn()
      .mockResolvedValueOnce(response({ id: "run-1" }, 201))
      .mockResolvedValueOnce(response({ completion_score: 80 }))
      .mockResolvedValueOnce(response({ created: 2, updated: 0, skipped: 0 }));
    vi.stubGlobal("fetch", fetchMock);

    await knowledgeApi.createOnboardingRun("base-1", {
      template_code: "default_business_v1",
      template_version: 1,
      answers: { "business.public_name": "Empresa Teste" },
    });
    await knowledgeApi.previewOnboardingRun("base-1", "run-1");
    await knowledgeApi.publishOnboardingRun("base-1", "run-1");

    expect(fetchMock.mock.calls[0][0]).toMatch(
      /\/knowledge\/bases\/base-1\/onboarding-runs$/,
    );
    expect(fetchMock.mock.calls[1][0]).toMatch(
      /\/knowledge\/bases\/base-1\/onboarding-runs\/run-1\/preview$/,
    );
    expect(fetchMock.mock.calls[2][0]).toMatch(
      /\/knowledge\/bases\/base-1\/onboarding-runs\/run-1\/publish$/,
    );
  });

  it("envia produto sob consulta sem valor numérico", async () => {
    const fetchMock = vi.fn().mockResolvedValue(response({ id: "product-1" }, 201));
    vi.stubGlobal("fetch", fetchMock);

    await knowledgeApi.createProduct("base-1", {
      name: "Projeto especial",
      description: null,
      category: null,
      price_mode: "on_request",
      price_amount: null,
      currency: "BRL",
      availability: "on_request",
      notes: null,
      sku: null,
      unit: null,
    });

    const [, request] = fetchMock.mock.calls[0] as [string, RequestInit];
    const payload = JSON.parse(String(request.body));
    expect(payload.price_mode).toBe("on_request");
    expect(payload.price_amount).toBeNull();
  });

  it("faz upload multipart sem definir Content-Type manualmente", async () => {
    const fetchMock = vi.fn().mockResolvedValue(response({ id: "document-1" }, 201));
    vi.stubGlobal("fetch", fetchMock);
    const file = new File(["nome,preco\nCaneca,39.90"], "catalogo.csv", {
      type: "text/csv",
    });

    await documentsApi.upload("base-1", file);

    const [url, request] = fetchMock.mock.calls[0] as [string, RequestInit];
    const headers = new Headers(request.headers);
    expect(url).toMatch(/\/knowledge\/bases\/base-1\/documents$/);
    expect(request.body).toBeInstanceOf(FormData);
    expect(headers.has("Content-Type")).toBe(false);
  });

  it("separa os comandos de processamento e indexação", async () => {
    const fetchMock = vi
      .fn()
      .mockResolvedValueOnce(response({ id: "document-1", status: "queued" }, 202))
      .mockResolvedValueOnce(
        response({ id: "document-1", index_status: "queued" }, 202),
      );
    vi.stubGlobal("fetch", fetchMock);

    await documentsApi.reprocess("document-1");
    await documentsApi.index("document-1");

    expect(fetchMock.mock.calls[0][0]).toMatch(/\/documents\/document-1\/reprocess$/);
    expect(fetchMock.mock.calls[1][0]).toMatch(/\/documents\/document-1\/index$/);
  });
});

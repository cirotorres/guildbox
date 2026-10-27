import { act, renderHook, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { saveAccessToken } from "../../../../auth/session";
import { useOnboardingRun } from "../../../../features/onboarding/useOnboardingRun";
import { templateFixture } from "./fixtures";

function response(body: unknown, status = 200) {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "Content-Type": "application/json" },
  });
}

const draft = {
  id: "run-1",
  company_id: "company-1",
  knowledge_base_id: null,
  published_base_id: null,
  template_code: "default_business_v2",
  template_version: 2,
  status: "draft",
  answers: { "business.public_name": "Loja", "agent.tone": "acolhedor e consultivo" },
  generated_preview: null,
  completion_score: 10,
  published_at: null,
  agent_behavior_pending: false,
  created_at: "2026-10-27T00:00:00Z",
  updated_at: "2026-10-27T00:00:00Z",
};

describe("useOnboardingRun", () => {
  beforeEach(() => {
    sessionStorage.clear();
    saveAccessToken("token");
  });

  afterEach(() => {
    vi.restoreAllMocks();
    vi.unstubAllGlobals();
  });

  it("renderiza só as seções da empresa", async () => {
    vi.stubGlobal(
      "fetch",
      vi
        .fn()
        .mockResolvedValueOnce(response(templateFixture))
        .mockResolvedValueOnce(response([draft])),
    );

    const { result } = renderHook(() => useOnboardingRun());

    await waitFor(() => expect(result.current.loading).toBe(false));
    expect(result.current.sections.map((section) => section.code)).toEqual([
      "business_identity",
      "customer_policies",
    ]);
    expect(result.current.answers["business.public_name"]).toBe("Loja");
  });

  it("salva rascunho com PATCH ao avançar de passo", async () => {
    const fetchMock = vi
      .fn()
      .mockResolvedValueOnce(response(templateFixture))
      .mockResolvedValueOnce(response([draft]))
      .mockResolvedValueOnce(response({ ...draft, answers: {} }));
    vi.stubGlobal("fetch", fetchMock);
    const { result } = renderHook(() => useOnboardingRun());
    await waitFor(() => expect(result.current.loading).toBe(false));

    act(() => result.current.setAnswer("business.public_name", "Loja Nova"));
    await act(async () => {
      await result.current.nextStep();
    });

    const [url, request] = fetchMock.mock.calls[2] as [string, RequestInit];
    expect(url).toMatch(/\/knowledge\/onboarding-runs\/run-1$/);
    expect(request.method).toBe("PATCH");
    expect(JSON.parse(String(request.body))).toEqual({
      answers: {
        "agent.tone": "acolhedor e consultivo",
        "business.public_name": "Loja Nova",
      },
    });
    expect(result.current.step).toBe(1);
  });

  it("cria o rascunho com POST quando ainda não existe", async () => {
    const fetchMock = vi
      .fn()
      .mockResolvedValueOnce(response(templateFixture))
      .mockResolvedValueOnce(response([]))
      .mockResolvedValueOnce(response(draft, 201));
    vi.stubGlobal("fetch", fetchMock);
    const { result } = renderHook(() => useOnboardingRun());
    await waitFor(() => expect(result.current.loading).toBe(false));

    act(() => result.current.setAnswer("business.public_name", "Loja"));
    await act(async () => {
      await result.current.nextStep();
    });

    const [url, request] = fetchMock.mock.calls[2] as [string, RequestInit];
    expect(url).toMatch(/\/knowledge\/onboarding-runs$/);
    expect(request.method).toBe("POST");
    expect(result.current.run?.id).toBe("run-1");
  });
});

import "@testing-library/jest-dom/vitest";
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter, Route, Routes, useLocation } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { AuthProvider } from "../../../auth/AuthContext";
import { saveAccessToken } from "../../../auth/session";
import { OnboardingCompanyPage } from "../../../pages/OnboardingCompanyPage";
import { templateFixture } from "../features/onboarding/fixtures";
import { stubFetchRoutes } from "../support/fetchRouter";

const draft = {
  id: "run-1",
  company_id: "company-1",
  knowledge_base_id: null,
  published_base_id: null,
  template_code: "default_business_v2",
  template_version: 2,
  status: "draft",
  answers: { "business.public_name": "Loja" },
  generated_preview: null,
  completion_score: 10,
  published_at: null,
  agent_behavior_pending: false,
  created_at: "2026-10-27T00:00:00Z",
  updated_at: "2026-10-27T00:00:00Z",
};

const preview = {
  template_code: "default_business_v2",
  template_version: 2,
  completion_score: 45,
  company_profile: { public_name: "Loja" },
  policies: [],
  faqs: [],
  products: [],
  services: [],
  agent_behavior: {},
  skipped: [],
};

function BaseStub() {
  const location = useLocation();
  return <p>{`base ${location.pathname} · ${(location.state as { success?: string })?.success}`}</p>;
}

function renderPage() {
  render(
    <MemoryRouter initialEntries={["/app/conhecimento/onboarding"]}>
      <AuthProvider>
        <Routes>
          <Route path="/app/conhecimento/onboarding" element={<OnboardingCompanyPage />} />
          <Route path="/app/conhecimento/:baseId" element={<BaseStub />} />
        </Routes>
      </AuthProvider>
    </MemoryRouter>,
  );
}

describe("página Onboarding da Empresa", () => {
  beforeEach(() => {
    sessionStorage.clear();
    saveAccessToken("token");
  });

  afterEach(() => {
    cleanup();
    vi.restoreAllMocks();
    vi.unstubAllGlobals();
  });

  it("renderiza só seções da empresa", async () => {
    stubFetchRoutes({
      "GET /knowledge/onboarding-templates/default_business_v2": () => ({ body: templateFixture }),
      "GET /knowledge/onboarding-runs": () => ({ body: [] }),
    });

    renderPage();

    expect(await screen.findByLabelText(/Qual é o nome público/)).toBeInTheDocument();
    expect(screen.getAllByText("Identidade da empresa").length).toBeGreaterThan(0);
    expect(screen.getByText("Políticas para o cliente")).toBeInTheDocument();
    expect(screen.getByText("Revisão")).toBeInTheDocument();
    expect(screen.queryByText("Comportamento do Funcionário Virtual")).not.toBeInTheDocument();
    expect(screen.queryByText(/Qual tom o assistente/)).not.toBeInTheDocument();
  });

  it("publica e redireciona para a base principal", async () => {
    const fetchMock = stubFetchRoutes({
      "GET /knowledge/onboarding-templates/default_business_v2": () => ({ body: templateFixture }),
      "GET /knowledge/onboarding-runs": () => ({ body: [draft] }),
      "PATCH /knowledge/onboarding-runs/run-1": () => ({ body: draft }),
      "POST /knowledge/onboarding-runs/run-1/preview": () => ({ body: preview }),
      "POST /knowledge/onboarding-runs/run-1/publish": () => ({
        body: {
          run: { ...draft, status: "published", published_base_id: "base-9" },
          created: 0,
          updated: 0,
          skipped: 0,
          target_ids: [],
          agent_behavior_pending: false,
        },
      }),
    });
    renderPage();
    await screen.findByLabelText(/Qual é o nome público/);

    fireEvent.click(screen.getByRole("button", { name: "Revisão" }));
    expect(await screen.findByText("Conteúdo que será publicado")).toBeInTheDocument();
    expect(screen.getByText(/utilizável para testes/)).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: /Publicar/ }));

    expect(
      await screen.findByText(
        "base /app/conhecimento/base-9 · Perfil e conhecimento publicados na Base principal",
      ),
    ).toBeInTheDocument();
    await waitFor(() =>
      expect(
        fetchMock.mock.calls.some(([, init]) => (init as RequestInit | undefined)?.method === "PATCH"),
      ).toBe(true),
    );
  });

  it("abre em modo leitura com nova revisão quando só há run publicado", async () => {
    const fetchMock = stubFetchRoutes({
      "GET /knowledge/onboarding-templates/default_business_v2": () => ({ body: templateFixture }),
      "GET /knowledge/onboarding-runs": () => ({
        body: [{ ...draft, status: "published", generated_preview: preview }],
      }),
      "POST /knowledge/onboarding-runs/run-1/revisions": () => ({
        status: 201,
        body: { ...draft, id: "run-2" },
      }),
    });
    renderPage();

    fireEvent.click(await screen.findByRole("button", { name: /Criar nova revisão/ }));

    await waitFor(() =>
      expect(fetchMock.mock.calls.map(([url]) => String(url))).toContain(
        "http://localhost:8000/api/v1/knowledge/onboarding-runs/run-1/revisions",
      ),
    );
    expect(await screen.findByLabelText(/Qual é o nome público/)).not.toBeDisabled();
  });
});

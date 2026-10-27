import "@testing-library/jest-dom/vitest";
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { AuthProvider } from "../../../auth/AuthContext";
import { saveAccessToken } from "../../../auth/session";
import { NewAgentPage } from "../../../pages/NewAgentPage";
import { templateFixture } from "../features/onboarding/fixtures";
import { stubFetchRoutes } from "../support/fetchRouter";

const channel = {
  id: "channel-1",
  company_id: "company-1",
  type: "instagram",
  name: "Instagram",
  external_username: null,
  connection_status: "connected",
  connection_updated_at: null,
  health_status: "healthy",
  health_checked_at: null,
  can_post: true,
  can_fetch_analytics: true,
  is_linked: true,
  is_active: true,
  created_at: "2026-10-27T00:00:00Z",
};

const primaryBase = {
  id: "base-1",
  company_id: "company-1",
  name: "Conhecimento principal",
  description: null,
  content_version: 1,
  structured_index_status: "ready",
  structured_index_version: 1,
  structured_indexed_at: null,
  status: "active",
  is_primary: true,
  created_at: "2026-10-27T00:00:00Z",
  updated_at: "2026-10-27T00:00:00Z",
};

const publishedRun = {
  id: "run-7",
  company_id: "company-1",
  knowledge_base_id: null,
  published_base_id: "base-1",
  template_code: "default_business_v2",
  template_version: 2,
  status: "published",
  answers: { "agent.tone": "acolhedor e consultivo" },
  generated_preview: null,
  completion_score: 50,
  published_at: "2026-10-27T00:00:00Z",
  agent_behavior_pending: true,
  created_at: "2026-10-27T00:00:00Z",
  updated_at: "2026-10-27T00:00:00Z",
};

function renderPage() {
  render(
    <MemoryRouter initialEntries={["/app/funcionarios/novo"]}>
      <AuthProvider>
        <Routes>
          <Route path="/app/funcionarios/novo" element={<NewAgentPage />} />
          <Route path="/app/funcionarios/:agentId" element={<p>detalhe do agent</p>} />
        </Routes>
      </AuthProvider>
    </MemoryRouter>,
  );
}

describe("criação do Funcionário em etapas", () => {
  beforeEach(() => {
    sessionStorage.clear();
    saveAccessToken("token");
  });

  afterEach(() => {
    cleanup();
    vi.restoreAllMocks();
    vi.unstubAllGlobals();
  });

  it("renderiza perguntas scope=agent na etapa 2 e envia o run aplicado", async () => {
    let createdBody: Record<string, unknown> = {};
    stubFetchRoutes({
      "GET /channels": () => ({ body: [channel] }),
      "GET /knowledge/bases": () => ({ body: [primaryBase] }),
      "GET /knowledge/onboarding-templates/default_business_v2": () => ({ body: templateFixture }),
      "GET /agents/suggestions": () => ({
        body: {
          available: true,
          objective: "Recepcionar clientes da Loja.",
          personality: "Cordial.",
          disclosure: "Sou a assistente virtual da Loja.",
          name_examples: ["Atendimento Loja"],
        },
      }),
      "GET /knowledge/onboarding-runs": () => ({ body: [publishedRun] }),
      "POST /agents": (init) => {
        createdBody = JSON.parse(String(init?.body)) as Record<string, unknown>;
        return { status: 201, body: { id: "agent-9" } };
      },
    });
    renderPage();

    fireEvent.click(await screen.findByRole("button", { name: "Atendimento Loja" }));
    const objectiveSuggestion = screen.getAllByRole("button", { name: /Usar sugestão/ })[0];
    fireEvent.click(objectiveSuggestion);
    fireEvent.change(screen.getByLabelText(/^Personalidade/), { target: { value: "Clara." } });

    fireEvent.click(screen.getByRole("button", { name: "2. Comportamento" }));
    expect(screen.getByText("Qual tom o assistente deve usar?")).toBeInTheDocument();
    expect(
      await screen.findByText("Preenchido a partir do onboarding da empresa."),
    ).toBeInTheDocument();
    expect(screen.getByLabelText(/Qual tom/)).toHaveValue("acolhedor e consultivo");

    fireEvent.click(screen.getByRole("button", { name: "3. Conhecimento e agenda" }));
    expect(screen.getByRole("checkbox", { name: /Conhecimento principal/ })).toBeDisabled();
    fireEvent.click(screen.getByRole("button", { name: /Criar Funcionário Virtual/ }));

    expect(await screen.findByText("detalhe do agent")).toBeInTheDocument();
    await waitFor(() => expect(createdBody.apply_onboarding_run_id).toBe("run-7"));
    expect(createdBody).toMatchObject({
      name: "Atendimento Loja",
      objective: "Recepcionar clientes da Loja.",
      communication_tone: "acolhedor e consultivo",
      knowledge_base_ids: ["base-1"],
    });
  });

  it("orienta a contar sobre a empresa quando não há sugestões", async () => {
    stubFetchRoutes({
      "GET /channels": () => ({ body: [channel] }),
      "GET /knowledge/bases": () => ({ body: [] }),
      "GET /knowledge/onboarding-templates/default_business_v2": () => ({ body: templateFixture }),
      "GET /agents/suggestions": () => ({
        body: {
          available: false,
          objective: null,
          personality: null,
          disclosure: null,
          name_examples: [],
        },
      }),
      "GET /knowledge/onboarding-runs": () => ({ body: [] }),
    });
    renderPage();

    expect(
      await screen.findByText(/Conte sobre a empresa primeiro/),
    ).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /Usar sugestão/ })).not.toBeInTheDocument();
  });
});

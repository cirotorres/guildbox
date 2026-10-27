import "@testing-library/jest-dom/vitest";
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { AuthProvider } from "../../../auth/AuthContext";
import { saveAccessToken } from "../../../auth/session";
import { AgentDetailPage } from "../../../pages/AgentDetailPage";
import { templateFixture } from "../features/onboarding/fixtures";
import { stubFetchRoutes, type RouteHandler } from "../support/fetchRouter";

const agent = {
  id: "agent-1",
  company_id: "company-1",
  channel_id: "channel-1",
  name: "Recepcionista",
  avatar_id: "icon-f-1",
  objective: "Atender.",
  personality: "Clara.",
  communication_tone: "Profissional e acolhedor",
  behavior_rules: [],
  timezone: "America/Fortaleza",
  weekly_schedule: {},
  outside_hours_behavior: "ignore_messages",
  outside_hours_message: null,
  appointments_enabled: false,
  emoji_usage: "few",
  disclosure: null,
  handoff_rules: [],
  forbidden_topics: [],
  never_promise: [],
  profile_extra_context: null,
  profile_excluded_fields: [],
  config_version: 1,
  status: "paused",
  created_at: "2026-10-27T00:00:00Z",
  updated_at: "2026-10-27T00:00:00Z",
};

const primary = {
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

function readiness(level: string) {
  return {
    score: level === "ready" ? 100 : 40,
    level,
    steps: [
      { code: "channel_connected", status: "done", title: "Conectar um canal", detail: "", href: null },
      { code: "company_profile", status: "attention", title: "Contar sobre a empresa", detail: "", href: null },
      { code: "playground_tested", status: "pending", title: "Testar no Playground", detail: "", href: null },
      { code: "agent_active", status: "pending", title: "Ativar", detail: "", href: null },
    ],
    next_step_code: "company_profile",
  };
}

function renderDetail(routes: Record<string, RouteHandler>) {
  const fetchMock = stubFetchRoutes({
    "GET /agents/agent-1": () => ({ body: agent }),
    "GET /agents/agent-1/knowledge-bases": () => ({ body: [] }),
    "GET /agents/change-requests": () => ({ body: [] }),
    "GET /channels": () => ({ body: [] }),
    "GET /knowledge/onboarding-templates/default_business_v2": () => ({ body: templateFixture }),
    "GET /agents/suggestions": () => ({
      body: { available: false, objective: null, personality: null, disclosure: null, name_examples: [] },
    }),
    "GET /knowledge/onboarding-runs": () => ({ body: [] }),
    ...routes,
  });
  render(
    <MemoryRouter initialEntries={["/app/funcionarios/agent-1"]}>
      <AuthProvider>
        <Routes>
          <Route path="/app/funcionarios/:agentId" element={<AgentDetailPage />} />
        </Routes>
      </AuthProvider>
    </MemoryRouter>,
  );
  return fetchMock;
}

function calledWith(fetchMock: ReturnType<typeof stubFetchRoutes>, method: string, path: string) {
  return fetchMock.mock.calls.some(
    ([url, init]) =>
      String(url).endsWith(`/api/v1${path}`) &&
      ((init as RequestInit | undefined)?.method ?? "GET") === method,
  );
}

describe("detalhe do Funcionário", () => {
  beforeEach(() => {
    sessionStorage.clear();
    saveAccessToken("token");
  });

  afterEach(() => {
    cleanup();
    vi.restoreAllMocks();
    vi.unstubAllGlobals();
  });

  it("pede confirmação antes de ativar quando level=testable", async () => {
    const fetchMock = renderDetail({
      "GET /knowledge/bases": () => ({ body: [primary] }),
      "GET /companies/me/readiness": () => ({ body: readiness("testable") }),
      "POST /agents/agent-1/activate": () => ({ body: { ...agent, status: "active" } }),
    });

    fireEvent.click(await screen.findByRole("button", { name: /^Ativar$/ }));

    expect(await screen.findByText(/Você pode ativar mesmo assim\./)).toBeInTheDocument();
    expect(screen.getByText(/Contar sobre a empresa, Testar no Playground/)).toBeInTheDocument();
    expect(calledWith(fetchMock, "POST", "/agents/agent-1/activate")).toBe(false);

    fireEvent.click(screen.getByRole("button", { name: "Ativar mesmo assim" }));

    await waitFor(() => expect(calledWith(fetchMock, "POST", "/agents/agent-1/activate")).toBe(true));
    expect(await screen.findByText("Funcionário Virtual ativado.")).toBeInTheDocument();
  });

  it("ativa direto quando a operação está pronta", async () => {
    const fetchMock = renderDetail({
      "GET /knowledge/bases": () => ({ body: [primary] }),
      "GET /companies/me/readiness": () => ({ body: readiness("ready") }),
      "POST /agents/agent-1/activate": () => ({ body: { ...agent, status: "active" } }),
    });

    fireEvent.click(await screen.findByRole("button", { name: /^Ativar$/ }));

    await waitFor(() => expect(calledWith(fetchMock, "POST", "/agents/agent-1/activate")).toBe(true));
    expect(screen.queryByText(/Você pode ativar mesmo assim\./)).not.toBeInTheDocument();
  });

  it("cria base principal a partir do estado vazio", async () => {
    const fetchMock = renderDetail({
      "GET /knowledge/bases": () => ({ body: [] }),
      "POST /knowledge/bases/primary": () => ({ body: primary }),
    });

    fireEvent.click(await screen.findByRole("button", { name: "3. Conhecimento e agenda" }));
    fireEvent.click(screen.getByRole("button", { name: "Criar Base principal" }));

    expect(await screen.findByRole("checkbox", { name: /Conhecimento principal/ })).toBeChecked();
    expect(calledWith(fetchMock, "POST", "/knowledge/bases/primary")).toBe(true);
  });
});

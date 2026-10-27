import "@testing-library/jest-dom/vitest";
import { cleanup, render, screen, within } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { AuthProvider } from "../../../auth/AuthContext";
import { saveAccessToken } from "../../../auth/session";
import { DashboardPage } from "../../../pages/DashboardPage";
import { stubFetchRoutes } from "../support/fetchRouter";

function step(code: string, status: string, title: string, href: string | null = "/app") {
  return { code, status, title, detail: `detalhe de ${title}`, href };
}

const testable = {
  score: 40,
  level: "testable",
  steps: [
    step("channel_connected", "done", "Conectar um canal", "/app/canais"),
    step("company_profile", "attention", "Contar sobre a empresa", "/app/conhecimento/onboarding"),
    step("offers", "pending", "Cadastrar o que você oferece"),
    step("agent_created", "done", "Criar o Funcionário"),
    step("playground_tested", "pending", "Testar no Playground"),
    step("agent_active", "pending", "Ativar"),
    step("knowledge_indexed", "attention", "Conhecimento atualizado", null),
  ],
  next_step_code: "company_profile",
};

function renderHome(readiness: unknown) {
  stubFetchRoutes({
    "GET /companies/me": () => ({
      body: { id: "company-1", name: "Loja A", plan: "basic", created_at: "2026-10-27T00:00:00Z" },
    }),
    "GET /channels": () => ({ body: [] }),
    "GET /agents": () => ({ body: [] }),
    "GET /conversations": () => ({ body: [] }),
    "GET /conversations/outbox/summary": () => ({
      body: {
        delivery_mode: "disabled",
        pending: 0,
        processing: 0,
        completed: 0,
        dead_letter: 0,
        due: 0,
        oldest_pending_at: null,
      },
    }),
    "GET /companies/me/readiness": () => ({ body: readiness }),
  });
  render(
    <MemoryRouter>
      <AuthProvider>
        <DashboardPage />
      </AuthProvider>
    </MemoryRouter>,
  );
}

describe("Home", () => {
  beforeEach(() => {
    sessionStorage.clear();
    saveAccessToken("token");
  });

  afterEach(() => {
    cleanup();
    vi.restoreAllMocks();
    vi.unstubAllGlobals();
  });

  it("renderiza primeiros passos com o próximo destacado", async () => {
    renderHome(testable);

    const section = await screen.findByRole("region", { name: "Primeiros passos" });
    const items = within(section).getAllByRole("listitem");
    expect(items).toHaveLength(7);
    const next = items.find((item) => item.getAttribute("aria-current") === "step");
    expect(next).toHaveTextContent("Contar sobre a empresa");
    expect(within(next as HTMLElement).getByText("Próximo passo")).toBeInTheDocument();
    expect(
      within(next as HTMLElement).getByRole("link", { name: /Contar sobre a empresa/ }),
    ).toHaveAttribute("href", "/app/conhecimento/onboarding");
    expect(within(section).getByText("40%")).toBeInTheDocument();
  });

  it("não contém rótulos F3/F4/F5", async () => {
    renderHome(testable);

    await screen.findByRole("region", { name: "Primeiros passos" });
    expect(screen.queryByText(/\bF[345]\b/)).not.toBeInTheDocument();
    expect(screen.queryByText(/próximos módulos/i)).not.toBeInTheDocument();
  });

  it("mostra linha compacta quando a operação está pronta", async () => {
    renderHome({ ...testable, score: 100, level: "ready", next_step_code: null });

    expect(await screen.findByText(/Operação pronta · 100%/)).toBeInTheDocument();
    expect(screen.queryByRole("region", { name: "Primeiros passos" })).not.toBeInTheDocument();
  });
});

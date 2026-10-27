import "@testing-library/jest-dom/vitest";
import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { AuthProvider } from "../../../auth/AuthContext";
import { saveAccessToken } from "../../../auth/session";
import { KnowledgeBasePage } from "../../../pages/KnowledgeBasePage";
import { stubFetchRoutes } from "../support/fetchRouter";

function base(isPrimary: boolean) {
  return {
    id: "base-1",
    company_id: "company-1",
    name: isPrimary ? "Conhecimento principal" : "Secundária",
    description: null,
    content_version: 1,
    structured_index_status: "ready",
    structured_index_version: 1,
    structured_indexed_at: null,
    status: "active",
    is_primary: isPrimary,
    created_at: "2026-10-27T00:00:00Z",
    updated_at: "2026-10-27T00:00:00Z",
  };
}

function renderBase(isPrimary: boolean) {
  stubFetchRoutes({
    "GET /knowledge/bases/base-1": () => ({ body: base(isPrimary) }),
    "GET /knowledge/bases/base-1/policies": () => ({ body: [] }),
    "GET /knowledge/bases/base-1/faqs": () => ({ body: [] }),
    "GET /knowledge/bases/base-1/products": () => ({ body: [] }),
    "GET /knowledge/bases/base-1/services": () => ({ body: [] }),
  });
  render(
    <MemoryRouter initialEntries={["/app/conhecimento/base-1"]}>
      <AuthProvider>
        <Routes>
          <Route path="/app/conhecimento/:baseId" element={<KnowledgeBasePage />} />
        </Routes>
      </AuthProvider>
    </MemoryRouter>,
  );
}

describe("página da Base de Conhecimento", () => {
  beforeEach(() => {
    sessionStorage.clear();
    saveAccessToken("token");
  });

  afterEach(() => {
    cleanup();
    vi.restoreAllMocks();
    vi.unstubAllGlobals();
  });

  it("mostra o cartão do onboarding da empresa só na Base principal", async () => {
    renderBase(true);

    fireEvent.click(await screen.findByRole("button", { name: /Onboarding/ }));

    expect(
      screen.getByText(/O onboarding da empresa fica em Conhecimento → Contar sobre a empresa/),
    ).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /Contar sobre a empresa/ })).toHaveAttribute(
      "href",
      "/app/conhecimento/onboarding",
    );
    expect(screen.queryByText("Onboarding guiado")).not.toBeInTheDocument();
  });

  it("não tem aba de onboarding em Base que não é a principal", async () => {
    renderBase(false);

    expect(await screen.findByRole("button", { name: /Políticas/ })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /Onboarding/ })).not.toBeInTheDocument();
  });
});

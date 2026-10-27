import "@testing-library/jest-dom/vitest";
import { cleanup, render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { AuthProvider } from "../../../auth/AuthContext";
import { saveAccessToken } from "../../../auth/session";
import { KnowledgeBasesPage } from "../../../pages/KnowledgeBasesPage";
import { stubFetchRoutes } from "../support/fetchRouter";

describe("página de Conhecimento", () => {
  beforeEach(() => {
    sessionStorage.clear();
    saveAccessToken("token");
  });

  afterEach(() => {
    cleanup();
    vi.restoreAllMocks();
    vi.unstubAllGlobals();
  });

  it("mostra o cartão do Perfil com completude e o selo da Base principal", async () => {
    stubFetchRoutes({
      "GET /knowledge/bases": () => ({
        body: [
          {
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
          },
        ],
      }),
      "GET /companies/me/profile": () => ({ body: { completion: 55 } }),
    });

    render(
      <MemoryRouter>
        <AuthProvider>
          <KnowledgeBasesPage />
        </AuthProvider>
      </MemoryRouter>,
    );

    expect(await screen.findByText("Perfil 55% preenchido")).toBeInTheDocument();
    expect(screen.getAllByRole("link", { name: /Contar sobre a empresa/ }).length).toBeGreaterThan(0);
    expect(await screen.findByText("Principal")).toBeInTheDocument();
  });
});

import { cleanup, render, screen } from "@testing-library/react";
import { BrowserRouter } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";

import { App } from "../../../App";
import { AuthProvider } from "../../../auth/AuthContext";
import { saveAccessToken } from "../../../auth/session";

describe("permissões de rota", () => {
  afterEach(() => {
    cleanup();
    sessionStorage.clear();
    vi.restoreAllMocks();
    vi.unstubAllGlobals();
  });

  it("impede que Operator abra a gestão de equipe por URL direta", async () => {
    saveAccessToken("operator-token");
    window.history.replaceState({}, "", "/app/equipe");
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue(
        new Response(
          JSON.stringify({
            id: "user-1",
            company_id: "company-1",
            name: "Operadora Ana",
            email: "ana@example.com",
            role: "operator",
            created_at: "2026-07-23T00:00:00Z",
          }),
          { status: 200, headers: { "Content-Type": "application/json" } },
        ),
      ),
    );

    render(
      <BrowserRouter>
        <AuthProvider>
          <App />
        </AuthProvider>
      </BrowserRouter>,
    );

    expect(
      await screen.findByRole("heading", { name: "Esta área é do proprietário" }),
    ).toBeInTheDocument();
  });

  it("impede que Operator crie um Agent por URL direta", async () => {
    saveAccessToken("operator-token");
    window.history.replaceState({}, "", "/app/funcionarios/novo");
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue(
        new Response(
          JSON.stringify({
            id: "user-1",
            company_id: "company-1",
            name: "Operadora Ana",
            email: "ana@example.com",
            role: "operator",
            created_at: "2026-07-23T00:00:00Z",
          }),
          { status: 200, headers: { "Content-Type": "application/json" } },
        ),
      ),
    );

    render(
      <BrowserRouter>
        <AuthProvider>
          <App />
        </AuthProvider>
      </BrowserRouter>,
    );

    expect(
      await screen.findByRole("heading", { name: "Esta área é do proprietário" }),
    ).toBeInTheDocument();
  });
});

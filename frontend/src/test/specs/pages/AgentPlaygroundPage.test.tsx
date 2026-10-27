import "@testing-library/jest-dom/vitest";
import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { AuthProvider } from "../../../auth/AuthContext";
import { saveAccessToken } from "../../../auth/session";
import { AgentPlaygroundPage } from "../../../pages/AgentPlaygroundPage";
import { stubFetchRoutes } from "../support/fetchRouter";

const agent = {
  id: "agent-1",
  company_id: "company-1",
  channel_id: "channel-1",
  name: "Bia",
  avatar_id: "icon-f-1",
  objective: "Atender.",
  personality: "Clara.",
  communication_tone: "Leve",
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

describe("Playground", () => {
  beforeEach(() => {
    sessionStorage.clear();
    saveAccessToken("token");
  });

  afterEach(() => {
    cleanup();
    vi.restoreAllMocks();
    vi.unstubAllGlobals();
  });

  it("traduz códigos de aviso conhecidos", async () => {
    stubFetchRoutes({
      "GET /agents/agent-1": () => ({ body: agent }),
      "POST /ai/agents/agent-1/playground": () => ({
        body: {
          answer: "Temos sim.",
          needs_human: false,
          sources: [],
          warnings: [
            "context_truncated:history",
            "context_truncated:evidence",
            "retrieval_degraded",
            "faq_direct_fallback",
            "instruction_leak",
            "codigo_desconhecido",
          ],
          persisted: false,
          channel_message_sent: false,
        },
      }),
    });
    render(
      <MemoryRouter initialEntries={["/app/funcionarios/agent-1/playground"]}>
        <AuthProvider>
          <Routes>
            <Route path="/app/funcionarios/:agentId/playground" element={<AgentPlaygroundPage />} />
          </Routes>
        </AuthProvider>
      </MemoryRouter>,
    );

    fireEvent.change(await screen.findByRole("textbox"), { target: { value: "tem vaga?" } });
    fireEvent.submit(screen.getByRole("textbox").closest("form")!);

    expect(
      await screen.findByText("Parte do histórico ficou fora do contexto enviado ao modelo."),
    ).toBeInTheDocument();
    expect(
      screen.getByText("Parte do conhecimento encontrado ficou fora do contexto enviado ao modelo."),
    ).toBeInTheDocument();
    expect(
      screen.getByText("Busca semântica indisponível; usada só a busca por palavras."),
    ).toBeInTheDocument();
    expect(
      screen.getByText("Modelo indisponível; respondido com o texto literal da FAQ."),
    ).toBeInTheDocument();
    expect(
      screen.getByText("A resposta repetia uma instrução interna e foi substituída."),
    ).toBeInTheDocument();
    expect(screen.getByText("codigo_desconhecido")).toBeInTheDocument();
    expect(screen.queryByText("context_truncated:history")).not.toBeInTheDocument();
  });
});

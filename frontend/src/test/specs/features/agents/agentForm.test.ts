import { describe, expect, it } from "vitest";

import type { Agent } from "../../../../api/types";
import {
  agentToDraft,
  changedConfiguration,
  draftToCreatePayload,
  emptyAgentDraft,
  validateAgentDraft,
} from "../../../../features/agents/agentForm";

const agent: Agent = {
  id: "agent-1",
  company_id: "company-1",
  channel_id: "channel-1",
  name: "Recepcionista",
  avatar_id: "icon-f-1",
  objective: "Recepcionar clientes.",
  personality: "Atenciosa.",
  communication_tone: "Profissional",
  behavior_rules: ["Não inventar"],
  timezone: "America/Fortaleza",
  weekly_schedule: {},
  outside_hours_behavior: "ignore_messages",
  outside_hours_message: null,
  appointments_enabled: false,
  emoji_usage: "few",
  disclosure: null,
  handoff_rules: ["cliente irritado"],
  forbidden_topics: [],
  never_promise: [],
  profile_extra_context: null,
  profile_excluded_fields: [],
  config_version: 1,
  status: "paused",
  created_at: "2026-07-23T00:00:00Z",
  updated_at: "2026-07-23T00:00:00Z",
};

describe("formulário de Funcionário Virtual", () => {
  it("torna explícita a agenda 24/7 recebida como objeto vazio", () => {
    expect(agentToDraft(agent).scheduleMode).toBe("always");
  });

  it("cria com horário comercial editável e nasce no canal escolhido", () => {
    const draft = emptyAgentDraft("channel-1");
    draft.name = "Consultora";
    draft.objective = "Atender clientes.";
    draft.personality = "Clara.";

    const payload = draftToCreatePayload(draft);

    expect(payload.channel_id).toBe("channel-1");
    expect(payload.avatar_id).toBe("icon-f-1");
    expect(payload.weekly_schedule.monday).toEqual([
      { start: "08:00", end: "18:00" },
    ]);
    expect(payload.weekly_schedule.saturday).toEqual([]);
    expect(payload.appointments_enabled).toBe(false);
  });

  it("envia agendamentos somente quando habilitados explicitamente", () => {
    const draft = emptyAgentDraft("channel-1");
    draft.name = "Consultora";
    draft.objective = "Atender clientes.";
    draft.personality = "Clara.";
    draft.appointmentsEnabled = true;

    expect(draftToCreatePayload(draft).appointments_enabled).toBe(true);
  });

  it("envia somente campos realmente alterados", () => {
    const draft = agentToDraft(agent);
    draft.name = "Consultora";

    expect(changedConfiguration(agent, draft)).toEqual({ name: "Consultora" });
  });

  it("envia alteração de avatar como configuração publicada", () => {
    const draft = agentToDraft(agent);
    draft.avatarId = "icon-m-2";

    expect(changedConfiguration(agent, draft)).toEqual({ avatar_id: "icon-m-2" });
  });

  it("envia troca de canal como alteração operacional", () => {
    const draft = agentToDraft(agent);
    draft.channelId = "channel-2";

    expect(changedConfiguration(agent, draft)).toEqual({
      channel_id: "channel-2",
    });
  });

  it("converte campos de comportamento e exclusões do perfil", () => {
    const draft = agentToDraft(agent);
    expect(draft.handoffRulesText).toBe("cliente irritado");
    expect(draft.emojiUsage).toBe("few");

    draft.emojiUsage = "none";
    draft.disclosure = "  Sou a assistente virtual.  ";
    draft.handoffRulesText = "cliente irritado\n  pedido de reembolso \n\n";
    draft.neverPromiseText = "resultado garantido";
    draft.profileExtraContext = "   ";
    draft.profileExcludedFields = ["address", "holidays"];

    expect(changedConfiguration(agent, draft)).toEqual({
      emoji_usage: "none",
      disclosure: "Sou a assistente virtual.",
      handoff_rules: ["cliente irritado", "pedido de reembolso"],
      never_promise: ["resultado garantido"],
      profile_excluded_fields: ["address", "holidays"],
    });
  });

  it("cria com comportamento padrão sem exclusões do perfil", () => {
    const draft = emptyAgentDraft("channel-1");
    const payload = draftToCreatePayload(draft);

    expect(payload.emoji_usage).toBe("few");
    expect(payload.disclosure).toBeNull();
    expect(payload.handoff_rules).toEqual([]);
    expect(payload.profile_extra_context).toBeNull();
    expect(payload.profile_excluded_fields).toEqual([]);
  });

  it("exige texto quando a resposta automática é selecionada", () => {
    const draft = agentToDraft(agent);
    draft.outsideHoursBehavior = "automatic_reply";
    draft.outsideHoursMessage = "";

    expect(validateAgentDraft(draft)).toContain("mensagem automática");
  });
});

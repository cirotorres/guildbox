import "@testing-library/jest-dom/vitest";
import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { AgentBehaviorStep } from "../../../../features/agents/AgentBehaviorStep";
import {
  applyOnboardingBehavior,
  emptyAgentDraft,
} from "../../../../features/agents/agentForm";
import { question, templateFixture } from "../onboarding/fixtures";

const agentSection = {
  ...templateFixture.sections[2],
  questions: [
    templateFixture.sections[2].questions[0],
    question({
      code: "agent.handoff_rules",
      label: "Quando chamar um atendente humano?",
      type: "list",
      target: { type: "agent", field: "handoff_rules", kind: null, category: null },
    }),
    question({
      code: "agent.disclosure",
      label: "Como o assistente deve se identificar?",
      type: "long_text",
      target: { type: "agent", field: "disclosure", kind: null, category: null },
    }),
  ],
};

describe("etapa de comportamento do Funcionário", () => {
  afterEach(cleanup);

  it("renderiza perguntas scope=agent e grava nos campos do Agent", () => {
    const onChange = vi.fn();
    const draft = emptyAgentDraft("channel-1");
    render(
      <AgentBehaviorStep
        section={agentSection}
        draft={draft}
        disabled={false}
        onChange={onChange}
      />,
    );

    expect(screen.getByText("Qual tom o assistente deve usar?")).toBeInTheDocument();
    fireEvent.change(screen.getByLabelText(/Qual tom/), {
      target: { value: "acolhedor e consultivo" },
    });
    expect(onChange).toHaveBeenLastCalledWith({
      ...draft,
      communicationTone: "acolhedor e consultivo",
    });
    fireEvent.change(screen.getByLabelText(/Quando chamar/), {
      target: { value: "cliente irritado\nreembolso" },
    });
    expect(onChange).toHaveBeenLastCalledWith({
      ...draft,
      handoffRulesText: "cliente irritado\nreembolso",
    });
  });

  it("mantém um tom personalizado como opção do select", () => {
    const draft = { ...emptyAgentDraft("channel-1"), communicationTone: "Premium e discreto" };
    render(
      <AgentBehaviorStep section={agentSection} draft={draft} disabled={false} onChange={vi.fn()} />,
    );

    expect(screen.getByLabelText(/Qual tom/)).toHaveValue("Premium e discreto");
  });

  it("usar sugestão preenche o campo", () => {
    const onChange = vi.fn();
    const draft = emptyAgentDraft("channel-1");
    render(
      <AgentBehaviorStep
        section={agentSection}
        draft={draft}
        disabled={false}
        suggestedDisclosure="Sou a assistente virtual da Loja."
        onChange={onChange}
      />,
    );

    fireEvent.click(screen.getByRole("button", { name: /Usar sugestão/ }));
    expect(onChange).toHaveBeenLastCalledWith({
      ...draft,
      disclosure: "Sou a assistente virtual da Loja.",
    });
  });

  it("pré-preenche a partir de agent_behavior_pending", () => {
    const draft = emptyAgentDraft("channel-1");

    const filled = applyOnboardingBehavior(draft, {
      "business.public_name": "Loja",
      "agent.tone": "acolhedor e consultivo",
      "agent.emoji_usage": "usar poucos emojis quando fizer sentido",
      "agent.disclosure": "Sou a assistente virtual.",
      "agent.handoff_rules": ["cliente irritado", "reembolso"],
      "agent.never_promise": ["desconto"],
    });

    expect(filled).toEqual({
      ...draft,
      communicationTone: "acolhedor e consultivo",
      emojiUsage: "few",
      disclosure: "Sou a assistente virtual.",
      handoffRulesText: "cliente irritado\nreembolso",
      neverPromiseText: "desconto",
    });
  });
});

import "@testing-library/jest-dom/vitest";
import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { OnboardingQuestionField } from "../../../../features/onboarding/OnboardingQuestionField";
import { question } from "./fixtures";

describe("campo de pergunta do onboarding", () => {
  afterEach(cleanup);

  it.each([
    ["short_text", "textbox"],
    ["long_text", "textbox"],
    ["list", "textbox"],
  ])("renderiza %s como campo de texto com ajuda e obrigatório", (type, role) => {
    const onChange = vi.fn();
    render(
      <OnboardingQuestionField
        question={question({ type, label: "Pergunta", help_text: "Ajuda", required: true })}
        value=""
        disabled={false}
        onChange={onChange}
      />,
    );

    expect(screen.getByText("Ajuda")).toBeInTheDocument();
    expect(screen.getByText("Obrigatório")).toBeInTheDocument();
    fireEvent.change(screen.getByRole(role), { target: { value: "Loja" } });
    expect(onChange).toHaveBeenCalledWith("Loja");
  });

  it("renderiza single_select com as opções do template", () => {
    const onChange = vi.fn();
    render(
      <OnboardingQuestionField
        question={question({
          type: "single_select",
          label: "Uso de emojis",
          options: [
            { value: "none", label: "Não usar" },
            { value: "few", label: "Usar poucos" },
          ],
        })}
        value=""
        disabled={false}
        onChange={onChange}
      />,
    );

    fireEvent.change(screen.getByRole("combobox"), { target: { value: "few" } });
    expect(onChange).toHaveBeenCalledWith("few");
    expect(screen.getByRole("option", { name: "Não usar" })).toBeInTheDocument();
  });

  it("renderiza catalog_list como lista repetível de serviços", () => {
    const onChange = vi.fn();
    render(
      <OnboardingQuestionField
        question={question({ code: "services", type: "catalog_list", label: "Serviços" })}
        value=""
        disabled={false}
        onChange={onChange}
      />,
    );

    fireEvent.click(screen.getByRole("button", { name: /Adicionar serviço/ }));
    const added = JSON.parse(onChange.mock.calls[0][0] as string) as Array<Record<string, unknown>>;
    expect(added).toHaveLength(1);
    expect(added[0].exige_agendamento).toBe(true);
  });

  it("renderiza faq_list como lista repetível de perguntas", () => {
    const onChange = vi.fn();
    render(
      <OnboardingQuestionField
        question={question({ code: "faqs", type: "faq_list", label: "FAQs" })}
        value={JSON.stringify([{ pergunta: "Tem Wi-Fi?", resposta: "Sim." }])}
        disabled={false}
        error="Seção: campo obrigatório."
        onChange={onChange}
      />,
    );

    expect(screen.getByDisplayValue("Tem Wi-Fi?")).toBeInTheDocument();
    expect(screen.getByText("Seção: campo obrigatório.")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: /Adicionar pergunta/ }));
    expect(JSON.parse(onChange.mock.calls[0][0] as string)).toHaveLength(2);
  });
});

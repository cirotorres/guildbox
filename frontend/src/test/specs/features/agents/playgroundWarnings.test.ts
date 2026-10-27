import { describe, expect, it } from "vitest";

import { describeWarning } from "../../../../features/agents/playgroundWarnings";

describe("describeWarning", () => {
  it("descreve a rota e a origem do roteador", () => {
    expect(describeWarning("router:catalog")).toBe("Rota decidida: catálogo.");
    expect(describeWarning("router:human_offer_reply")).toBe(
      "Rota decidida: resposta à oferta de atendimento humano.",
    );
    expect(describeWarning("router_source:llm")).toBe("Roteado pelo planner (modelo).");
    expect(describeWarning("router_source:fallback")).toBe(
      "Planner indisponível; usado o roteador determinístico.",
    );
    expect(describeWarning("router_fallback:timeout")).toBe(
      "Falha do planner: tempo esgotado.",
    );
    expect(describeWarning("router:rota_nova")).toBe("Rota decidida: rota_nova.");
  });
});

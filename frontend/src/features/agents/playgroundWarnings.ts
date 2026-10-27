const warningLabels: Record<string, string> = {
  insufficient_knowledge: "Conhecimento insuficiente para uma resposta segura.",
  human_offer_pending: "O Agent ofereceu chamar um atendente humano.",
  human_offer_accepted: "O cliente aceitou atendimento humano.",
  human_offer_declined: "O cliente recusou atendimento humano.",
  human_requested: "O cliente solicitou atendimento humano.",
  appointment_guardrail: "Agenda protegida contra simulação pelo modelo.",
  provider_unavailable: "O provedor de IA está indisponível.",
  answer_validation_failed: "A resposta não passou pela validação de segurança.",
  answer_rejected: "A resposta não passou pela validação de segurança.",
  retrieval_degraded: "Busca semântica indisponível; usada só a busca por palavras.",
  retrieval_unavailable: "A busca de conhecimento está indisponível.",
  faq_direct_fallback: "Modelo indisponível; respondido com o texto literal da FAQ.",
  catalog_price_fallback: "Modelo indisponível; respondido com o preço do catálogo.",
  instruction_leak: "A resposta repetia uma instrução interna e foi substituída.",
};

const truncatedBlockLabels: Record<string, string> = {
  system: "Parte das instruções e da Ficha da Empresa ficou fora do contexto enviado ao modelo.",
  history: "Parte do histórico ficou fora do contexto enviado ao modelo.",
  evidence: "Parte do conhecimento encontrado ficou fora do contexto enviado ao modelo.",
};

const routeLabels: Record<string, string> = {
  answer: "resposta com conhecimento",
  catalog: "catálogo",
  scheduling: "agenda",
  human: "atendimento humano",
  clarify: "pedir esclarecimento",
  social: "conversa social",
  human_offer_reply: "resposta à oferta de atendimento humano",
};

const routerSourceLabels: Record<string, string> = {
  llm: "Roteado pelo planner (modelo).",
  fallback: "Planner indisponível; usado o roteador determinístico.",
};

const routerFailureLabels: Record<string, string> = {
  timeout: "tempo esgotado",
  provider_error: "erro do provedor",
  invalid_json: "resposta fora de JSON",
  schema_violation: "resposta fora do formato",
  tools_unsupported: "modelo sem suporte a ferramentas",
};

/** Texto legível para um código de aviso do backend; desconhecido volta como está. */
export function describeWarning(code: string): string {
  const [prefix, detail] = code.split(":", 2);
  if (prefix === "context_truncated" && detail && truncatedBlockLabels[detail]) {
    return truncatedBlockLabels[detail];
  }
  if (prefix === "router" && detail) {
    return `Rota decidida: ${routeLabels[detail] ?? detail}.`;
  }
  if (prefix === "router_source" && detail && routerSourceLabels[detail]) {
    return routerSourceLabels[detail];
  }
  if (prefix === "router_fallback" && detail) {
    return `Falha do planner: ${routerFailureLabels[detail] ?? detail}.`;
  }
  return warningLabels[code] ?? code;
}

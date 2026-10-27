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

/** Texto legível para um código de aviso do backend; desconhecido volta como está. */
export function describeWarning(code: string): string {
  const [prefix, detail] = code.split(":", 2);
  if (prefix === "context_truncated" && detail && truncatedBlockLabels[detail]) {
    return truncatedBlockLabels[detail];
  }
  return warningLabels[code] ?? code;
}

import type {
  KnowledgeOnboardingAnswers,
  KnowledgeOnboardingQuestionDefinition,
  KnowledgeOnboardingRun,
  KnowledgeOnboardingSectionDefinition,
} from "../../api/types";

// Respostas são editadas como texto e convertidas no formato da API ao salvar.
export type AnswerDrafts = Record<string, string>;

export type FaqDraft = { pergunta: string; resposta: string };

export type CatalogDraft = {
  name: string;
  description: string;
  category: string;
  preco: string;
  duracao_minutos: string;
  exige_agendamento: boolean;
  sku: string;
  unit: string;
};

export type MissingRequiredQuestion = { code: string; label: string; sectionTitle: string };

export function stringifyAnswer(value: unknown) {
  if (value === undefined || value === null) return "";
  if (Array.isArray(value) || typeof value === "object") {
    return JSON.stringify(value, null, 2);
  }
  return String(value);
}

function linesOf(value: string) {
  return value
    .split("\n")
    .map((line) => line.trim())
    .filter(Boolean);
}

export function parseAnswer(question: KnowledgeOnboardingQuestionDefinition, value: string) {
  const trimmed = value.trim();
  if (!trimmed) return undefined;
  if (question.type === "list") {
    return linesOf(trimmed);
  }
  if (question.type === "catalog_list" || question.type === "faq_list") {
    return JSON.parse(trimmed) as unknown;
  }
  return trimmed;
}

export function parseListValue<T>(value: string, mapItem: (item: unknown) => T): T[] {
  if (!value.trim()) return [];
  try {
    const parsed = JSON.parse(value) as unknown;
    return Array.isArray(parsed) ? parsed.map(mapItem) : [];
  } catch {
    return [];
  }
}

function asRecord(value: unknown): Record<string, unknown> {
  return value && typeof value === "object" ? (value as Record<string, unknown>) : {};
}

function asText(value: unknown) {
  return value === undefined || value === null ? "" : String(value);
}

export function normalizeFaqDraft(item: unknown): FaqDraft {
  const record = asRecord(item);
  return {
    pergunta: asText(record.pergunta ?? record.question),
    resposta: asText(record.resposta ?? record.answer),
  };
}

export function normalizeCatalogDraft(item: unknown): CatalogDraft {
  const record = asRecord(item);
  return {
    name: asText(record.name ?? record.nome),
    description: asText(record.description ?? record.descricao),
    category: asText(record.category ?? record.categoria),
    preco: asText(record.preco ?? record.price_amount ?? record.price),
    duracao_minutos: asText(record.duracao_minutos ?? record.duration_minutes ?? record.duration),
    exige_agendamento: Boolean(record.exige_agendamento ?? record.requires_scheduling ?? false),
    sku: asText(record.sku),
    unit: asText(record.unit ?? record.unidade),
  };
}

export function encodeList(items: unknown[]) {
  return JSON.stringify(items, null, 2);
}

export function answersToDrafts(answers: KnowledgeOnboardingAnswers | undefined): AnswerDrafts {
  return Object.fromEntries(
    Object.entries(answers ?? {}).map(([key, value]) => [key, stringifyAnswer(value)]),
  );
}

export function isQuestionFilled(question: KnowledgeOnboardingQuestionDefinition, value: string) {
  if (!value.trim()) return false;
  if (question.type === "list") return linesOf(value).length > 0;
  if (question.type === "faq_list") {
    return parseListValue(value, normalizeFaqDraft).some(
      (item) => item.pergunta.trim() && item.resposta.trim(),
    );
  }
  if (question.type === "catalog_list") {
    return parseListValue(value, normalizeCatalogDraft).some((item) => item.name.trim());
  }
  return true;
}

export function findMissingRequired(
  sections: KnowledgeOnboardingSectionDefinition[],
  drafts: AnswerDrafts,
): MissingRequiredQuestion[] {
  return sections.flatMap((section) =>
    section.questions
      .filter((question) => question.required && !isQuestionFilled(question, drafts[question.code] ?? ""))
      .map((question) => ({ code: question.code, label: question.label, sectionTitle: section.title })),
  );
}

/** Converte os rascunhos exibidos e preserva respostas de perguntas não exibidas. */
export function buildAnswers(
  questions: KnowledgeOnboardingQuestionDefinition[],
  drafts: AnswerDrafts,
  stored: KnowledgeOnboardingAnswers = {},
): KnowledgeOnboardingAnswers {
  const shown = new Set(questions.map((question) => question.code));
  const payload: KnowledgeOnboardingAnswers = Object.fromEntries(
    Object.entries(stored).filter(([code]) => !shown.has(code)),
  );
  for (const question of questions) {
    const value = parseAnswer(question, drafts[question.code] ?? "");
    if (value !== undefined) payload[question.code] = value;
  }
  return payload;
}

export function isOpenDraft(run: KnowledgeOnboardingRun | null | undefined) {
  return run?.status === "draft" || run?.status === "ready_to_publish";
}

export function completionBand(score: number) {
  if (score >= 90) return "pronto para atendimento real";
  if (score >= 70) return "bom para atendimento assistido";
  if (score >= 40) return "utilizável para testes";
  return "incompleto";
}

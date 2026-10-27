import {
  CheckCircle2,
  ClipboardList,
  Eye,
  Plus,
  Rocket,
  Save,
  Trash2,
} from "lucide-react";
import { useCallback, useEffect, useMemo, useState, type FormEvent } from "react";

import { ApiError } from "../../api/client";
import { knowledgeApi } from "../../api/knowledge";
import type {
  CompanyProfileField,
  KnowledgeOnboardingAnswers,
  KnowledgeOnboardingPreview,
  KnowledgeOnboardingPreviewCatalogItem,
  KnowledgeOnboardingQuestionDefinition,
  KnowledgeOnboardingRun,
  KnowledgeOnboardingTemplateDefinition,
} from "../../api/types";
import { Alert } from "../../components/Feedback";
import { EmptyPanel, PageSkeleton, StatusBadge } from "../../components/PageElements";
import { PROFILE_FIELD_DEFINITIONS } from "../company/profileFields";
import { policyCategoryLabels } from "./policyCategories";

function stringifyAnswer(value: unknown) {
  if (value === undefined || value === null) return "";
  if (Array.isArray(value) || typeof value === "object") {
    return JSON.stringify(value, null, 2);
  }
  return String(value);
}

function parseAnswer(question: KnowledgeOnboardingQuestionDefinition, value: string) {
  const trimmed = value.trim();
  if (!trimmed) return undefined;
  if (question.type === "list") {
    return trimmed
      .split("\n")
      .map((line) => line.trim())
      .filter(Boolean);
  }
  if (question.type === "catalog_list" || question.type === "faq_list") {
    return JSON.parse(trimmed) as unknown;
  }
  return trimmed;
}

type FaqDraft = {
  pergunta: string;
  resposta: string;
};

type CatalogDraft = {
  name: string;
  description: string;
  category: string;
  preco: string;
  duracao_minutos: string;
  exige_agendamento: boolean;
  sku: string;
  unit: string;
};

type CatalogKind = "service" | "product";
type MissingRequiredQuestion = {
  code: string;
  label: string;
  sectionTitle: string;
};

function parseListValue<T>(value: string, mapItem: (item: unknown) => T): T[] {
  if (!value.trim()) return [];
  try {
    const parsed = JSON.parse(value) as unknown;
    if (!Array.isArray(parsed)) return [];
    return parsed.map(mapItem);
  } catch {
    return [];
  }
}

function asRecord(value: unknown): Record<string, unknown> {
  return value && typeof value === "object" ? (value as Record<string, unknown>) : {};
}

function asText(value: unknown) {
  if (value === undefined || value === null) return "";
  return String(value);
}

function normalizeFaqDraft(item: unknown): FaqDraft {
  const record = asRecord(item);
  return {
    pergunta: asText(record.pergunta ?? record.question),
    resposta: asText(record.resposta ?? record.answer),
  };
}

function normalizeCatalogDraft(item: unknown): CatalogDraft {
  const record = asRecord(item);
  return {
    name: asText(record.name ?? record.nome),
    description: asText(record.description ?? record.descricao),
    category: asText(record.category ?? record.categoria),
    preco: asText(record.preco ?? record.price_amount ?? record.price),
    duracao_minutos: asText(
      record.duracao_minutos ?? record.duration_minutes ?? record.duration,
    ),
    exige_agendamento: Boolean(
      record.exige_agendamento ?? record.requires_scheduling ?? false,
    ),
    sku: asText(record.sku),
    unit: asText(record.unit ?? record.unidade),
  };
}

function encodeList(items: unknown[]) {
  return JSON.stringify(items, null, 2);
}

function companySections(template: KnowledgeOnboardingTemplateDefinition | null) {
  // Comportamento do Agent é respondido no formulário do Funcionário (0004).
  return template?.sections.filter((section) => section.scope !== "agent") ?? [];
}

function isOutdatedRun(
  run: KnowledgeOnboardingRun | null,
  template: KnowledgeOnboardingTemplateDefinition | null,
) {
  return Boolean(
    run &&
      template &&
      (run.template_code !== template.code || run.template_version !== template.version),
  );
}

function compatibleAnswers(
  answers: KnowledgeOnboardingAnswers,
  template: KnowledgeOnboardingTemplateDefinition,
) {
  const codes = new Set(
    template.sections.flatMap((section) => section.questions.map((question) => question.code)),
  );
  return Object.fromEntries(Object.entries(answers).filter(([code]) => codes.has(code)));
}

function getEditableRun(runs: KnowledgeOnboardingRun[]) {
  return runs.find((run) => run.status !== "published") ?? null;
}

function getCurrentRun(runs: KnowledgeOnboardingRun[]) {
  return getEditableRun(runs) ?? runs[0] ?? null;
}

function answersToFormState(answers: KnowledgeOnboardingAnswers | undefined) {
  return Object.fromEntries(
    Object.entries(answers ?? {}).map(([key, value]) => [
      key,
      stringifyAnswer(value),
    ]),
  );
}

function isQuestionFilled(
  question: KnowledgeOnboardingQuestionDefinition,
  value: string,
) {
  const trimmed = value.trim();
  if (!trimmed) return false;
  if (question.type === "list") {
    return trimmed
      .split("\n")
      .map((line) => line.trim())
      .filter(Boolean).length > 0;
  }
  if (question.type === "faq_list") {
    return parseListValue(value, normalizeFaqDraft).some(
      (item) => item.pergunta.trim() && item.resposta.trim(),
    );
  }
  if (question.type === "catalog_list") {
    return parseListValue(value, normalizeCatalogDraft).some((item) =>
      item.name.trim(),
    );
  }
  return true;
}

function findMissingRequiredQuestions(
  template: KnowledgeOnboardingTemplateDefinition | null,
  answers: Record<string, string>,
) {
  const missing: MissingRequiredQuestion[] = [];
  for (const section of companySections(template)) {
    for (const question of section.questions) {
      if (
        question.required &&
        !isQuestionFilled(question, answers[question.code] ?? "")
      ) {
        missing.push({
          code: question.code,
          label: question.label,
          sectionTitle: section.title,
        });
      }
    }
  }
  return missing;
}

export function KnowledgeOnboardingPanel({
  baseId,
  isOwner,
  baseActive,
  onPublished,
}: {
  baseId: string;
  isOwner: boolean;
  baseActive: boolean;
  onPublished: () => void;
}) {
  const [template, setTemplate] =
    useState<KnowledgeOnboardingTemplateDefinition | null>(null);
  const [run, setRun] = useState<KnowledgeOnboardingRun | null>(null);
  const [answers, setAnswers] = useState<Record<string, string>>({});
  const [preview, setPreview] = useState<KnowledgeOnboardingPreview | null>(null);
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [success, setSuccess] = useState("");
  const [showRequiredErrors, setShowRequiredErrors] = useState(false);

  const load = useCallback(async () => {
    setLoading(true);
    setError("");
    try {
      const [templateResult, runs] = await Promise.all([
        knowledgeApi.getOnboardingTemplate(),
        knowledgeApi.listOnboardingRuns(baseId),
      ]);
      const draft = getCurrentRun(runs);
      setTemplate(templateResult);
      setRun(draft);
      setPreview(draft?.generated_preview ?? null);
      setAnswers(answersToFormState(draft?.answers));
    } catch (caught) {
      setError(
        caught instanceof ApiError
          ? caught.message
          : "Falha ao carregar onboarding.",
      );
    } finally {
      setLoading(false);
    }
  }, [baseId]);

  useEffect(() => {
    void load();
  }, [load]);

  const sections = useMemo(() => companySections(template), [template]);
  const allQuestions = useMemo(
    () => sections.flatMap((section) => section.questions),
    [sections],
  );
  const outdatedRun = isOutdatedRun(run, template);

  const parsedAnswers = useCallback((): KnowledgeOnboardingAnswers => {
    // Respostas de perguntas não exibidas aqui (comportamento) ficam no run.
    const shown = new Set(allQuestions.map((question) => question.code));
    const payload: KnowledgeOnboardingAnswers = Object.fromEntries(
      Object.entries(run?.answers ?? {}).filter(([code]) => !shown.has(code)),
    );
    for (const question of allQuestions) {
      const value = parseAnswer(question, answers[question.code] ?? "");
      if (value !== undefined) {
        payload[question.code] = value;
      }
    }
    return payload;
  }, [allQuestions, answers, run]);

  const missingRequiredQuestions = useMemo(
    () => findMissingRequiredQuestions(template, answers),
    [answers, template],
  );

  const missingRequiredByCode = useMemo(
    () =>
      new Map(
        missingRequiredQuestions.map((question) => [
          question.code,
          `${question.sectionTitle}: campo obrigatório.`,
        ]),
      ),
    [missingRequiredQuestions],
  );

  function ensureRequiredQuestions() {
    setShowRequiredErrors(true);
    if (missingRequiredQuestions.length === 0) return true;
    setError(
      `Preencha ${missingRequiredQuestions.length} campo(s) obrigatório(s) antes de continuar.`,
    );
    return false;
  }

  async function saveDraft() {
    if (!template) return null;
    const payload = parsedAnswers();
    if (Object.keys(payload).length === 0) {
      throw new Error("Preencha ao menos uma resposta antes de salvar.");
    }
    const saved = run
      ? await knowledgeApi.updateOnboardingRun(baseId, run.id, payload)
      : await knowledgeApi.createOnboardingRun(baseId, {
          template_code: template.code,
          template_version: template.version,
          answers: payload,
        });
    setRun(saved);
    setPreview(saved.generated_preview);
    return saved;
  }

  async function handleSave(event: FormEvent) {
    event.preventDefault();
    if (!ensureRequiredQuestions()) return;
    setBusy(true);
    setError("");
    setSuccess("");
    try {
      await saveDraft();
      setSuccess("Rascunho de onboarding salvo.");
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Falha ao salvar rascunho.");
    } finally {
      setBusy(false);
    }
  }

  async function handlePreview() {
    if (!ensureRequiredQuestions()) return;
    setBusy(true);
    setError("");
    setSuccess("");
    try {
      const saved = await saveDraft();
      if (!saved) return;
      const generated = await knowledgeApi.previewOnboardingRun(baseId, saved.id);
      setPreview(generated);
      setSuccess("Preview gerado. Revise antes de publicar.");
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Falha ao gerar preview.");
    } finally {
      setBusy(false);
    }
  }

  async function handlePublish() {
    if (!run || !ensureRequiredQuestions()) return;
    setBusy(true);
    setError("");
    setSuccess("");
    try {
      const saved = await saveDraft();
      if (!saved) return;
      const result = await knowledgeApi.publishOnboardingRun(baseId, saved.id);
      setRun(result.run);
      setPreview(result.run.generated_preview);
      setSuccess(
        `Publicado: ${result.created} criados, ${result.updated} atualizados. ` +
          "O Perfil da Empresa foi atualizado." +
          (result.agent_behavior_pending
            ? " As respostas de comportamento serão aplicadas ao criar ou editar um Funcionário."
            : ""),
      );
      onPublished();
    } catch (caught) {
      setError(caught instanceof ApiError ? caught.message : "Falha ao publicar.");
    } finally {
      setBusy(false);
    }
  }

  async function handleCreateRevision() {
    if (!template || !run) return;
    setBusy(true);
    setError("");
    setSuccess("");
    try {
      const saved = await knowledgeApi.createOnboardingRun(baseId, {
        template_code: template.code,
        template_version: template.version,
        answers: compatibleAnswers(run.answers, template),
      });
      setRun(saved);
      setPreview(saved.generated_preview);
      setAnswers(answersToFormState(saved.answers));
      setShowRequiredErrors(false);
      setSuccess(
        outdatedRun
          ? "Nova revisão criada no template atual com as respostas compatíveis."
          : "Nova revisão criada a partir do onboarding publicado.",
      );
    } catch (caught) {
      setError(
        caught instanceof ApiError
          ? caught.message
          : "Falha ao criar nova revisão.",
      );
    } finally {
      setBusy(false);
    }
  }

  if (loading) return <PageSkeleton rows={5} />;
  if (!template) {
    return (
      <EmptyPanel
        icon={<ClipboardList />}
        title="Template indisponível"
        description="Não foi possível carregar as perguntas do onboarding."
      />
    );
  }

  const canEdit = isOwner && baseActive && run?.status !== "published" && !outdatedRun;
  const needsRevision = run?.status === "published" || outdatedRun;

  return (
    <div className="knowledge-onboarding">
      {error && <Alert>{error}</Alert>}
      {success && <Alert tone="success">{success}</Alert>}
      {!baseActive && (
        <Alert tone="info">
          Restaure a Base antes de salvar ou publicar o onboarding.
        </Alert>
      )}
      {outdatedRun && run?.status !== "published" && (
        <Alert tone="warning">
          Este rascunho usa um template antigo e não pode mais ser publicado. Crie uma
          nova revisão: as respostas compatíveis são copiadas para o template atual.
        </Alert>
      )}
      {run?.status === "published" && (
        <Alert tone="info">
          Este onboarding já foi publicado. Crie uma nova revisão para alterar o
          conteúdo guiado sem editar a publicação anterior diretamente.
        </Alert>
      )}
      {showRequiredErrors && missingRequiredQuestions.length > 0 && (
        <Alert tone="warning">
          Campos obrigatórios pendentes:{" "}
          {missingRequiredQuestions.map((question) => question.label).join(", ")}.
        </Alert>
      )}

      <div className="knowledge-onboarding__hero">
        <span>
          <ClipboardList />
        </span>
        <div>
          <p className="eyebrow">Onboarding guiado</p>
          <h2>{template.title}</h2>
          <p>
            {template.description ??
              "Responda o essencial para preencher o Perfil da Empresa, políticas, FAQ, serviços e produtos."}
          </p>
        </div>
        <StatusBadge tone={preview ? "success" : "neutral"}>
          {preview ? `${preview.completion_score}% completo` : "Sem preview"}
        </StatusBadge>
      </div>

      <form className="knowledge-onboarding__form" onSubmit={handleSave}>
        {sections.map((section) => (
          <section className="knowledge-onboarding-section" key={section.code}>
            <header>
              <h3>{section.title}</h3>
              {section.description && <p>{section.description}</p>}
            </header>
            <div className="knowledge-onboarding-section__questions">
              {section.questions.map((question) => (
                <OnboardingQuestionField
                  key={question.code}
                  question={question}
                  value={answers[question.code] ?? ""}
                  disabled={!canEdit || busy}
                  error={
                    showRequiredErrors
                      ? missingRequiredByCode.get(question.code)
                      : undefined
                  }
                  onChange={(value) =>
                    setAnswers((current) => ({
                      ...current,
                      [question.code]: value,
                    }))
                  }
                />
              ))}
            </div>
          </section>
        ))}

        {isOwner && (
          <div className="knowledge-onboarding__actions">
            {needsRevision ? (
              <button
                className="button button--primary"
                disabled={!baseActive || busy}
                type="button"
                onClick={() => void handleCreateRevision()}
              >
                <Plus size={16} /> Criar nova revisão
              </button>
            ) : (
              <>
                <button
                  className="button button--secondary"
                  disabled={!canEdit || busy}
                  type="submit"
                >
                  <Save size={16} /> {busy ? "Salvando…" : "Salvar rascunho"}
                </button>
                <button
                  className="button button--secondary"
                  disabled={!canEdit || busy}
                  type="button"
                  onClick={() => void handlePreview()}
                >
                  <Eye size={16} /> Gerar preview
                </button>
                <button
                  className="button button--primary"
                  disabled={!canEdit || busy || !run}
                  type="button"
                  onClick={() => void handlePublish()}
                >
                  <Rocket size={16} /> Publicar na Base
                </button>
              </>
            )}
          </div>
        )}
      </form>

      {preview && <OnboardingPreview preview={preview} />}
    </div>
  );
}

function OnboardingQuestionField({
  question,
  value,
  disabled,
  error,
  onChange,
}: {
  question: KnowledgeOnboardingQuestionDefinition;
  value: string;
  disabled: boolean;
  error?: string;
  onChange: (value: string) => void;
}) {
  const id = `onboarding-${question.code.replaceAll(".", "-")}`;

  if (question.type === "faq_list") {
    return (
      <FaqListField
        question={question}
        value={value}
        disabled={disabled}
        error={error}
        onChange={onChange}
      />
    );
  }

  if (question.type === "catalog_list") {
    return (
      <CatalogListField
        question={question}
        value={value}
        disabled={disabled}
        kind={question.code === "products" ? "product" : "service"}
        error={error}
        onChange={onChange}
      />
    );
  }

  return (
    <label
      className={`form-field knowledge-onboarding-field${
        error ? " knowledge-onboarding-field--error" : ""
      }`}
      htmlFor={id}
    >
      <span>
        {question.label}
        {question.required && <small>Obrigatório</small>}
      </span>
      {question.help_text && <em>{question.help_text}</em>}
      {question.type === "single_select" ? (
        <select
          id={id}
          disabled={disabled}
          value={value}
          onChange={(event) => onChange(event.target.value)}
        >
          <option value="">Selecione…</option>
          {question.options.map((option) => (
            <option key={option.value} value={option.value}>
              {option.label}
            </option>
          ))}
        </select>
      ) : (
        <textarea
          id={id}
          disabled={disabled}
          rows={
            question.type === "short_text"
              ? 2
              : question.type === "list"
                  ? 5
                  : 4
          }
          maxLength={question.max_length ?? undefined}
          placeholder={question.placeholder ?? undefined}
          value={value}
          onChange={(event) => onChange(event.target.value)}
        />
      )}
      {question.destinations.length > 0 && (
        <strong>{question.destinations.join(" · ")}</strong>
      )}
      {error && <p className="knowledge-onboarding-field__error">{error}</p>}
    </label>
  );
}

function FaqListField({
  question,
  value,
  disabled,
  error,
  onChange,
}: {
  question: KnowledgeOnboardingQuestionDefinition;
  value: string;
  disabled: boolean;
  error?: string;
  onChange: (value: string) => void;
}) {
  const list = parseListValue(value, normalizeFaqDraft);

  function updateItem(index: number, patch: Partial<FaqDraft>) {
    const next = list.map((item, currentIndex) =>
      currentIndex === index ? { ...item, ...patch } : item,
    );
    onChange(encodeList(next));
  }

  function addItem() {
    onChange(encodeList([...list, { pergunta: "", resposta: "" }]));
  }

  function removeItem(index: number) {
    onChange(encodeList(list.filter((_, currentIndex) => currentIndex !== index)));
  }

  return (
    <div
      className={`form-field knowledge-onboarding-field knowledge-onboarding-list-field${
        error ? " knowledge-onboarding-field--error" : ""
      }`}
    >
      <span>
        {question.label}
        {question.required && <small>Obrigatório</small>}
      </span>
      {question.help_text && <em>{question.help_text}</em>}
      <div className="knowledge-repeatable-list">
        {list.map((item, index) => (
          <article className="knowledge-repeatable-card" key={`faq-${index}`}>
            <header>
              <strong>FAQ {index + 1}</strong>
              <button
                className="button button--ghost knowledge-repeatable-remove"
                disabled={disabled}
                type="button"
                onClick={() => removeItem(index)}
              >
                <Trash2 size={14} /> Remover
              </button>
            </header>
            <div className="knowledge-repeatable-grid">
              <label className="form-field">
                <span>Pergunta</span>
                <input
                  disabled={disabled}
                  placeholder="Ex.: Qual é o horário de funcionamento?"
                  value={item.pergunta}
                  onChange={(event) =>
                    updateItem(index, { pergunta: event.target.value })
                  }
                />
              </label>
              <label className="form-field">
                <span>Resposta</span>
                <textarea
                  disabled={disabled}
                  placeholder="Ex.: Atendemos de segunda a sexta..."
                  rows={3}
                  value={item.resposta}
                  onChange={(event) =>
                    updateItem(index, { resposta: event.target.value })
                  }
                />
              </label>
            </div>
          </article>
        ))}
        <button
          className="button button--secondary knowledge-repeatable-add"
          disabled={disabled}
          type="button"
          onClick={addItem}
        >
          <Plus size={16} /> Adicionar pergunta
        </button>
      </div>
      {question.destinations.length > 0 && (
        <strong>{question.destinations.join(" · ")}</strong>
      )}
      {error && <p className="knowledge-onboarding-field__error">{error}</p>}
    </div>
  );
}

function CatalogListField({
  question,
  value,
  disabled,
  kind,
  error,
  onChange,
}: {
  question: KnowledgeOnboardingQuestionDefinition;
  value: string;
  disabled: boolean;
  kind: CatalogKind;
  error?: string;
  onChange: (value: string) => void;
}) {
  const list = parseListValue(value, normalizeCatalogDraft);
  const noun = kind === "service" ? "serviço" : "produto";

  function updateItem(index: number, patch: Partial<CatalogDraft>) {
    const next = list.map((item, currentIndex) =>
      currentIndex === index ? { ...item, ...patch } : item,
    );
    onChange(encodeList(next));
  }

  function addItem() {
    onChange(
      encodeList([
        ...list,
        {
          name: "",
          description: "",
          category: "",
          preco: "",
          duracao_minutos: "",
          exige_agendamento: kind === "service",
          sku: "",
          unit: "",
        },
      ]),
    );
  }

  function removeItem(index: number) {
    onChange(encodeList(list.filter((_, currentIndex) => currentIndex !== index)));
  }

  return (
    <div
      className={`form-field knowledge-onboarding-field knowledge-onboarding-list-field${
        error ? " knowledge-onboarding-field--error" : ""
      }`}
    >
      <span>
        {question.label}
        {question.required && <small>Obrigatório</small>}
      </span>
      {question.help_text && <em>{question.help_text}</em>}
      <div className="knowledge-repeatable-list">
        {list.map((item, index) => (
          <article className="knowledge-repeatable-card" key={`${kind}-${index}`}>
            <header>
              <strong>
                {kind === "service" ? "Serviço" : "Produto"} {index + 1}
              </strong>
              <button
                className="button button--ghost knowledge-repeatable-remove"
                disabled={disabled}
                type="button"
                onClick={() => removeItem(index)}
              >
                <Trash2 size={14} /> Remover
              </button>
            </header>
            <div className="knowledge-repeatable-grid">
              <label className="form-field">
                <span>Nome</span>
                <input
                  disabled={disabled}
                  placeholder={
                    kind === "service"
                      ? "Ex.: Consulta inicial"
                      : "Ex.: Shampoo fortificante"
                  }
                  value={item.name}
                  onChange={(event) =>
                    updateItem(index, { name: event.target.value })
                  }
                />
              </label>
              <label className="form-field">
                <span>Categoria</span>
                <input
                  disabled={disabled}
                  placeholder={kind === "service" ? "Ex.: Atendimento" : "Ex.: Varejo"}
                  value={item.category}
                  onChange={(event) =>
                    updateItem(index, { category: event.target.value })
                  }
                />
              </label>
              <label className="form-field knowledge-repeatable-grid__wide">
                <span>Descrição</span>
                <textarea
                  disabled={disabled}
                  placeholder={`Explique quando o ${noun} é indicado e qualquer observação útil.`}
                  rows={3}
                  value={item.description}
                  onChange={(event) =>
                    updateItem(index, { description: event.target.value })
                  }
                />
              </label>
              <label className="form-field">
                <span>Preço</span>
                <input
                  disabled={disabled}
                  placeholder="Ex.: 120.00 ou sob consulta"
                  value={item.preco}
                  onChange={(event) =>
                    updateItem(index, { preco: event.target.value })
                  }
                />
              </label>
              {kind === "service" ? (
                <>
                  <label className="form-field">
                    <span>Duração em minutos</span>
                    <input
                      disabled={disabled}
                      inputMode="numeric"
                      placeholder="Ex.: 45"
                      value={item.duracao_minutos}
                      onChange={(event) =>
                        updateItem(index, {
                          duracao_minutos: event.target.value,
                        })
                      }
                    />
                  </label>
                  <label className="knowledge-repeatable-checkbox">
                    <input
                      checked={item.exige_agendamento}
                      disabled={disabled}
                      type="checkbox"
                      onChange={(event) =>
                        updateItem(index, {
                          exige_agendamento: event.target.checked,
                        })
                      }
                    />
                    Exige agendamento
                  </label>
                </>
              ) : (
                <>
                  <label className="form-field">
                    <span>SKU/código</span>
                    <input
                      disabled={disabled}
                      placeholder="Opcional"
                      value={item.sku}
                      onChange={(event) =>
                        updateItem(index, { sku: event.target.value })
                      }
                    />
                  </label>
                  <label className="form-field">
                    <span>Unidade</span>
                    <input
                      disabled={disabled}
                      placeholder="Ex.: unidade, frasco, pacote"
                      value={item.unit}
                      onChange={(event) =>
                        updateItem(index, { unit: event.target.value })
                      }
                    />
                  </label>
                </>
              )}
            </div>
          </article>
        ))}
        <button
          className="button button--secondary knowledge-repeatable-add"
          disabled={disabled}
          type="button"
          onClick={addItem}
        >
          <Plus size={16} /> Adicionar {noun}
        </button>
      </div>
      {question.destinations.length > 0 && (
        <strong>{question.destinations.join(" · ")}</strong>
      )}
      {error && <p className="knowledge-onboarding-field__error">{error}</p>}
    </div>
  );
}

function profilePreviewItems(preview: KnowledgeOnboardingPreview) {
  return PROFILE_FIELD_DEFINITIONS.flatMap((field) => {
    const value = preview.company_profile?.[field.key as CompanyProfileField];
    if (value === undefined || value === null || (Array.isArray(value) && !value.length)) {
      return [];
    }
    return [{ title: field.label, body: Array.isArray(value) ? value.join(", ") : value }];
  });
}

function OnboardingPreview({ preview }: { preview: KnowledgeOnboardingPreview }) {
  const profileItems = profilePreviewItems(preview);
  const policies = preview.policies ?? [];
  const totalItems =
    policies.length +
    preview.faqs.length +
    preview.products.length +
    preview.services.length;
  const behaviorPending = Object.keys(preview.agent_behavior ?? {}).length > 0;
  return (
    <section className="knowledge-onboarding-preview">
      <header>
        <div>
          <p className="eyebrow">Preview</p>
          <h3>Conteúdo que será publicado</h3>
        </div>
        <StatusBadge tone="success">
          <CheckCircle2 size={14} /> {totalItems} itens
        </StatusBadge>
      </header>
      <div className="knowledge-onboarding-preview__grid">
        <PreviewGroup title="Perfil da empresa" items={profileItems} />
        <PreviewGroup
          title="Políticas"
          items={policies.map((item) => ({
            title: `${item.title} (${policyCategoryLabels[item.category]})`,
            body: item.content,
          }))}
        />
        <PreviewGroup
          title="FAQ"
          items={preview.faqs.map((item) => ({
            title: item.question,
            body: item.answer,
          }))}
        />
        <PreviewGroup
          title="Serviços"
          items={preview.services.map((item) => ({
            title: item.name,
            body: formatCatalogPreview(item),
          }))}
        />
        <PreviewGroup
          title="Produtos"
          items={preview.products.map((item) => ({
            title: item.name,
            body: formatCatalogPreview(item),
          }))}
        />
      </div>
      {behaviorPending && (
        <Alert tone="info">
          As respostas de comportamento serão aplicadas ao criar ou editar um Funcionário.
        </Alert>
      )}
      {preview.skipped.length > 0 && (
        <div className="knowledge-onboarding-preview__skipped">
          <strong>Pendências:</strong>
          {preview.skipped.map((item) => (
            <span key={item}>{item}</span>
          ))}
        </div>
      )}
    </section>
  );
}

function formatCatalogPreview(item: KnowledgeOnboardingPreviewCatalogItem) {
  const details = [
    item.description ?? "Sem descrição.",
    item.category ? `Categoria: ${item.category}` : null,
    item.price_amount
      ? `Preço: ${item.currency} ${item.price_amount}`
      : item.price_mode === "on_request"
        ? "Preço: sob consulta"
        : null,
    item.duration_minutes ? `Duração: ${item.duration_minutes} min` : null,
    item.kind === "service"
      ? `Agendamento: ${item.requires_scheduling ? "exige horário" : "não obrigatório"}`
      : null,
    item.availability ? `Disponibilidade: ${item.availability}` : null,
  ].filter(Boolean);
  return details.join("\n");
}

function PreviewGroup({
  title,
  items,
}: {
  title: string;
  items: Array<{ title: string; body: string }>;
}) {
  return (
    <article>
      <h4>
        {title} <span>{items.length}</span>
      </h4>
      {items.length === 0 ? (
        <p>Nenhum item gerado.</p>
      ) : (
        items.slice(0, 4).map((item) => (
          <div key={`${title}-${item.title}`}>
            <strong>{item.title}</strong>
            <p>{item.body}</p>
          </div>
        ))
      )}
    </article>
  );
}

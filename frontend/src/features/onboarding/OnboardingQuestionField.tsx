import { Plus, Trash2 } from "lucide-react";

import type { KnowledgeOnboardingQuestionDefinition } from "../../api/types";
import {
  type CatalogDraft,
  type FaqDraft,
  encodeList,
  normalizeCatalogDraft,
  normalizeFaqDraft,
  parseListValue,
} from "./answers";

type CatalogKind = "service" | "product";

export function OnboardingQuestionField({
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
        kind={
          question.target?.kind === "product" || question.code === "products"
            ? "product"
            : "service"
        }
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
      {error && <p className="knowledge-onboarding-field__error">{error}</p>}
    </div>
  );
}

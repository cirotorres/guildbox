import { X } from "lucide-react";
import { useEffect, useState, type FormEvent } from "react";

import type {
  FAQ,
  Policy,
  PolicyCategory,
  PolicyPayload,
  Product,
  ProductPayload,
  Service,
  ServicePayload,
} from "../../api/types";
import { FormField } from "../../components/FormField";
import { policyCategoryLabels } from "./policyCategories";

export type KnowledgeItemKind = "policy" | "faq" | "product" | "service";
export type KnowledgeItem = Policy | FAQ | Product | Service;
export type KnowledgeItemPayload =
  | PolicyPayload
  | { question: string; answer: string }
  | ProductPayload
  | ServicePayload;

interface CatalogDraft {
  name: string;
  description: string;
  category: string;
  priceMode: "fixed" | "starting_at" | "on_request";
  priceAmount: string;
  currency: string;
  availability: "available" | "unavailable" | "on_request";
  notes: string;
  sku: string;
  unit: string;
  durationMinutes: string;
  requiresScheduling: boolean;
}

const emptyCatalog: CatalogDraft = {
  name: "",
  description: "",
  category: "",
  priceMode: "fixed",
  priceAmount: "",
  currency: "BRL",
  availability: "available",
  notes: "",
  sku: "",
  unit: "",
  durationMinutes: "",
  requiresScheduling: false,
};

export function KnowledgeItemDialog({
  kind,
  item,
  busy,
  onClose,
  onSave,
}: {
  kind: KnowledgeItemKind;
  item?: KnowledgeItem | null;
  busy: boolean;
  onClose: () => void;
  onSave: (payload: KnowledgeItemPayload) => void;
}) {
  const [title, setTitle] = useState("");
  const [content, setContent] = useState("");
  const [category, setCategory] = useState<PolicyCategory>("other");
  const [priority, setPriority] = useState("100");
  const [question, setQuestion] = useState("");
  const [answer, setAnswer] = useState("");
  const [catalog, setCatalog] = useState<CatalogDraft>(emptyCatalog);

  useEffect(() => {
    if (kind === "policy" && item && "content" in item) {
      setTitle(item.title);
      setContent(item.content);
      setCategory(item.category);
      setPriority(String(item.priority));
    } else if (kind === "faq" && item && "question" in item) {
      setQuestion(item.question);
      setAnswer(item.answer);
    } else if (
      (kind === "product" || kind === "service") &&
      item &&
      "price_mode" in item
    ) {
      setCatalog({
        name: item.name,
        description: item.description ?? "",
        category: item.category ?? "",
        priceMode: item.price_mode,
        priceAmount: item.price_amount ?? "",
        currency: item.currency,
        availability: item.availability,
        notes: item.notes ?? "",
        sku: "sku" in item ? item.sku ?? "" : "",
        unit: "unit" in item ? item.unit ?? "" : "",
        durationMinutes:
          "duration_minutes" in item && item.duration_minutes !== null
            ? String(item.duration_minutes)
            : "",
        requiresScheduling:
          "requires_scheduling" in item ? item.requires_scheduling : false,
      });
    }
  }, [item, kind]);

  function catalogChange<K extends keyof CatalogDraft>(
    key: K,
    value: CatalogDraft[K],
  ) {
    setCatalog((current) => ({ ...current, [key]: value }));
  }

  function submit(event: FormEvent) {
    event.preventDefault();
    if (kind === "policy") {
      onSave({
        title: title.trim(),
        content: content.trim(),
        category,
        priority: Number(priority),
      });
      return;
    }
    if (kind === "faq") {
      onSave({ question: question.trim(), answer: answer.trim() });
      return;
    }
    const common = {
      name: catalog.name.trim(),
      description: catalog.description.trim() || null,
      category: catalog.category.trim() || null,
      price_mode: catalog.priceMode,
      price_amount:
        catalog.priceMode === "on_request" ? null : catalog.priceAmount || null,
      currency: catalog.currency.trim().toUpperCase(),
      availability: catalog.availability,
      notes: catalog.notes.trim() || null,
    };
    if (kind === "product") {
      onSave({
        ...common,
        sku: catalog.sku.trim() || null,
        unit: catalog.unit.trim() || null,
      });
    } else {
      onSave({
        ...common,
        duration_minutes: catalog.durationMinutes
          ? Number(catalog.durationMinutes)
          : null,
        requires_scheduling: catalog.requiresScheduling,
      });
    }
  }

  const labels = {
    policy: "Política",
    faq: "Pergunta frequente",
    product: "Produto",
    service: "Serviço",
  };

  return (
    <div className="dialog-backdrop knowledge-dialog-backdrop" role="presentation">
      <div
        className="dialog knowledge-dialog"
        role="dialog"
        aria-modal="true"
        aria-labelledby="knowledge-dialog-title"
      >
        <button
          className="dialog__close"
          aria-label="Fechar"
          disabled={busy}
          type="button"
          onClick={onClose}
        >
          <X size={18} />
        </button>
        <p className="eyebrow">{item ? "Editar conteúdo" : "Novo conteúdo"}</p>
        <h2 id="knowledge-dialog-title">
          {item ? "Editar" : "Adicionar"} {labels[kind].toLowerCase()}
        </h2>
        <form onSubmit={submit}>
          {kind === "policy" && (
            <>
              <FormField
                label="Título"
                name="policy_title"
                maxLength={255}
                value={title}
                onChange={(event) => setTitle(event.target.value)}
                required
              />
              <label className="form-field">
                <span>Categoria</span>
                <select
                  value={category}
                  onChange={(event) => setCategory(event.target.value as PolicyCategory)}
                >
                  {Object.entries(policyCategoryLabels).map(([value, label]) => (
                    <option key={value} value={value}>
                      {label}
                    </option>
                  ))}
                </select>
              </label>
              <label className="form-field">
                <span>Conteúdo</span>
                <textarea
                  rows={5}
                  maxLength={5000}
                  value={content}
                  onChange={(event) => setContent(event.target.value)}
                  required
                />
                <small>Texto que pode ser dito ao cliente, como numa placa no balcão.</small>
              </label>
              <FormField
                label="Prioridade"
                name="policy_priority"
                type="number"
                min={0}
                max={1000}
                value={priority}
                hint="Números menores têm precedência."
                onChange={(event) => setPriority(event.target.value)}
                required
              />
            </>
          )}
          {kind === "faq" && (
            <>
              <label className="form-field">
                <span>Pergunta</span>
                <textarea
                  rows={3}
                  maxLength={2000}
                  value={question}
                  onChange={(event) => setQuestion(event.target.value)}
                  required
                />
              </label>
              <label className="form-field">
                <span>Resposta</span>
                <textarea
                  rows={5}
                  maxLength={5000}
                  value={answer}
                  onChange={(event) => setAnswer(event.target.value)}
                  required
                />
              </label>
            </>
          )}
          {(kind === "product" || kind === "service") && (
            <>
              <div className="form-grid">
                <FormField
                  label="Nome"
                  name="catalog_name"
                  maxLength={255}
                  value={catalog.name}
                  onChange={(event) => catalogChange("name", event.target.value)}
                  required
                />
                <FormField
                  label="Categoria"
                  name="catalog_category"
                  maxLength={255}
                  value={catalog.category}
                  onChange={(event) => catalogChange("category", event.target.value)}
                />
                <label className="form-field form-field--wide">
                  <span>Descrição</span>
                  <textarea
                    rows={3}
                    maxLength={5000}
                    value={catalog.description}
                    onChange={(event) =>
                      catalogChange("description", event.target.value)
                    }
                  />
                </label>
                <label className="form-field">
                  <span>Preço</span>
                  <select
                    value={catalog.priceMode}
                    onChange={(event) =>
                      catalogChange(
                        "priceMode",
                        event.target.value as CatalogDraft["priceMode"],
                      )
                    }
                  >
                    <option value="fixed">Preço fixo</option>
                    <option value="starting_at">A partir de</option>
                    <option value="on_request">Sob consulta</option>
                  </select>
                </label>
                {catalog.priceMode !== "on_request" && (
                  <FormField
                    label="Valor"
                    name="price_amount"
                    type="number"
                    min={0}
                    step="0.01"
                    value={catalog.priceAmount}
                    onChange={(event) =>
                      catalogChange("priceAmount", event.target.value)
                    }
                    required
                  />
                )}
                <FormField
                  label="Moeda"
                  name="currency"
                  minLength={3}
                  maxLength={3}
                  value={catalog.currency}
                  onChange={(event) => catalogChange("currency", event.target.value)}
                  required
                />
                <label className="form-field">
                  <span>Disponibilidade</span>
                  <select
                    value={catalog.availability}
                    onChange={(event) =>
                      catalogChange(
                        "availability",
                        event.target.value as CatalogDraft["availability"],
                      )
                    }
                  >
                    <option value="available">Disponível</option>
                    <option value="unavailable">Indisponível</option>
                    <option value="on_request">Sob consulta</option>
                  </select>
                </label>
                {kind === "product" ? (
                  <>
                    <FormField
                      label="SKU"
                      name="sku"
                      maxLength={100}
                      value={catalog.sku}
                      onChange={(event) => catalogChange("sku", event.target.value)}
                    />
                    <FormField
                      label="Unidade"
                      name="unit"
                      maxLength={50}
                      placeholder="unidade, kg, caixa…"
                      value={catalog.unit}
                      onChange={(event) => catalogChange("unit", event.target.value)}
                    />
                  </>
                ) : (
                  <>
                    <FormField
                      label="Duração em minutos"
                      name="duration_minutes"
                      type="number"
                      min={1}
                      max={525600}
                      value={catalog.durationMinutes}
                      onChange={(event) =>
                        catalogChange("durationMinutes", event.target.value)
                      }
                    />
                    <label className="checkbox-field">
                      <input
                        type="checkbox"
                        checked={catalog.requiresScheduling}
                        onChange={(event) =>
                          catalogChange("requiresScheduling", event.target.checked)
                        }
                      />
                      Requer agendamento
                    </label>
                  </>
                )}
                <label className="form-field form-field--wide">
                  <span>Observações</span>
                  <textarea
                    rows={3}
                    maxLength={5000}
                    value={catalog.notes}
                    onChange={(event) => catalogChange("notes", event.target.value)}
                  />
                </label>
              </div>
            </>
          )}
          <div className="form-actions">
            <button
              className="button button--secondary"
              type="button"
              disabled={busy}
              onClick={onClose}
            >
              Cancelar
            </button>
            <button className="button button--primary" disabled={busy}>
              {busy ? "Salvando…" : item ? "Salvar alterações" : `Adicionar ${labels[kind]}`}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}

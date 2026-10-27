import {
  Archive,
  ArrowLeft,
  BookOpen,
  Box,
  ClipboardList,
  FileQuestion,
  FileSpreadsheet,
  Pencil,
  Plus,
  RotateCcw,
  Save,
  ScrollText,
  Star,
  Wrench,
} from "lucide-react";
import { useCallback, useEffect, useMemo, useState, type FormEvent } from "react";
import { Link, useLocation, useParams } from "react-router-dom";

import { ApiError } from "../api/client";
import { knowledgeApi } from "../api/knowledge";
import type {
  FAQ,
  KnowledgeBase,
  Policy,
  PolicyPayload,
  Product,
  ProductPayload,
  Service,
  ServicePayload,
} from "../api/types";
import { useAuth } from "../auth/AuthContext";
import { Alert } from "../components/Feedback";
import { FormField } from "../components/FormField";
import { EmptyPanel, PageHeader, PageSkeleton, StatusBadge } from "../components/PageElements";
import { DocumentsPanel } from "../features/knowledge/DocumentsPanel";
import {
  KnowledgeItemDialog,
  type KnowledgeItem,
  type KnowledgeItemKind,
  type KnowledgeItemPayload,
} from "../features/knowledge/KnowledgeItemDialog";
import { policyCategoryLabels } from "../features/knowledge/policyCategories";

type Tab = "onboarding" | "policies" | "faqs" | "products" | "services" | "documents";

const tabs: Array<{ key: Tab; label: string; icon: typeof ScrollText }> = [
  { key: "policies", label: "Políticas", icon: ScrollText },
  { key: "faqs", label: "FAQ", icon: FileQuestion },
  { key: "services", label: "Serviços", icon: Wrench },
  { key: "products", label: "Produtos", icon: Box },
  { key: "documents", label: "Documentos", icon: FileSpreadsheet },
  { key: "onboarding", label: "Onboarding", icon: ClipboardList },
];

const availabilityLabel = {
  available: "Disponível",
  unavailable: "Indisponível",
  on_request: "Sob consulta",
};

function formatPrice(item: Product | Service) {
  if (item.price_mode === "on_request" || item.price_amount === null) {
    return "Sob consulta";
  }
  const amount = new Intl.NumberFormat("pt-BR", {
    style: "currency",
    currency: item.currency,
  }).format(Number(item.price_amount));
  return item.price_mode === "starting_at" ? `A partir de ${amount}` : amount;
}

export function KnowledgeBasePage() {
  const { baseId = "" } = useParams();
  const { user } = useAuth();
  const [base, setBase] = useState<KnowledgeBase | null>(null);
  const [policies, setPolicies] = useState<Policy[]>([]);
  const [faqs, setFaqs] = useState<FAQ[]>([]);
  const [products, setProducts] = useState<Product[]>([]);
  const [services, setServices] = useState<Service[]>([]);
  const [tab, setTab] = useState<Tab>("policies");
  const [showArchived, setShowArchived] = useState(false);
  const [dialog, setDialog] = useState<{
    kind: KnowledgeItemKind;
    item?: KnowledgeItem;
  } | null>(null);
  const [editingBase, setEditingBase] = useState(false);
  const [baseName, setBaseName] = useState("");
  const [baseDescription, setBaseDescription] = useState("");
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");
  const location = useLocation();
  const [success, setSuccess] = useState(
    (location.state as { success?: string } | null)?.success ?? "",
  );
  const isOwner = user?.role === "owner";
  const baseActive = base?.status === "active";

  const load = useCallback(async () => {
    setLoading(true);
    setError("");
    try {
      const [baseResult, policyList, faqList, productList, serviceList] =
        await Promise.all([
          knowledgeApi.getBase(baseId),
          knowledgeApi.listPolicies(baseId),
          knowledgeApi.listFaqs(baseId),
          knowledgeApi.listProducts(baseId),
          knowledgeApi.listServices(baseId),
        ]);
      setBase(baseResult);
      setBaseName(baseResult.name);
      setBaseDescription(baseResult.description ?? "");
      setPolicies(policyList);
      setFaqs(faqList);
      setProducts(productList);
      setServices(serviceList);
    } catch (caught) {
      setError(caught instanceof ApiError ? caught.message : "Falha ao carregar Base.");
    } finally {
      setLoading(false);
    }
  }, [baseId]);

  useEffect(() => {
    void load();
  }, [load]);

  const activeItems = useMemo(
    () => ({
      policies: policies.filter((item) => showArchived || item.status === "active"),
      faqs: faqs.filter((item) => showArchived || item.status === "active"),
      products: products.filter((item) => showArchived || item.status === "active"),
      services: services.filter((item) => showArchived || item.status === "active"),
    }),
    [faqs, policies, products, services, showArchived],
  );

  async function saveBase(event: FormEvent) {
    event.preventDefault();
    if (!base) return;
    setSaving(true);
    setError("");
    try {
      const updated = await knowledgeApi.updateBase(base.id, {
        name: baseName.trim(),
        description: baseDescription.trim() || null,
      });
      setBase(updated);
      setEditingBase(false);
      setSuccess("Dados da Base atualizados.");
    } catch (caught) {
      setError(caught instanceof ApiError ? caught.message : "Falha ao atualizar Base.");
    } finally {
      setSaving(false);
    }
  }

  async function markAsPrimary() {
    if (!base) return;
    setSaving(true);
    setError("");
    setSuccess("");
    try {
      setBase(await knowledgeApi.updateBase(base.id, { is_primary: true }));
      setSuccess("Esta é agora a Base principal da empresa.");
    } catch (caught) {
      setError(
        caught instanceof ApiError ? caught.message : "Não foi possível marcar a Base principal.",
      );
    } finally {
      setSaving(false);
    }
  }

  async function toggleBaseStatus() {
    if (!base) return;
    setSaving(true);
    setError("");
    setSuccess("");
    try {
      const updated = await knowledgeApi.updateBase(base.id, {
        status: base.status === "active" ? "archived" : "active",
      });
      setBase(updated);
      setSuccess(updated.status === "active" ? "Base restaurada." : "Base arquivada.");
    } catch (caught) {
      setError(
        caught instanceof ApiError
          ? caught.message
          : "Não foi possível alterar o estado da Base.",
      );
    } finally {
      setSaving(false);
    }
  }

  async function indexStructuredKnowledge() {
    if (!base) return;
    setSaving(true);
    setError("");
    setSuccess("");
    try {
      const result = await knowledgeApi.indexStructuredKnowledge(base.id);
      setBase(await knowledgeApi.getBase(base.id));
      setSuccess(
        "status" in result
          ? "Atualização do conhecimento enfileirada."
          : `Índice semântico atualizado: ${result.indexed} itens indexados.`,
      );
    } catch (caught) {
      setBase(await knowledgeApi.getBase(base.id));
      setError(
        caught instanceof ApiError
          ? caught.message
          : "Falha ao indexar conhecimento estruturado.",
      );
    } finally {
      setSaving(false);
    }
  }

  async function saveItem(payload: KnowledgeItemPayload) {
    if (!dialog || !base) return;
    setSaving(true);
    setError("");
    setSuccess("");
    try {
      const { kind, item } = dialog;
      if (kind === "policy") {
        const data = payload as PolicyPayload;
        const saved =
          item && "content" in item
            ? await knowledgeApi.updatePolicy(item.id, data)
            : await knowledgeApi.createPolicy(base.id, data);
        setPolicies((current) =>
          item ? current.map((entry) => (entry.id === saved.id ? saved : entry)) : [...current, saved].sort((a, b) => a.priority - b.priority),
        );
      } else if (kind === "faq") {
        const data = payload as { question: string; answer: string };
        const saved =
          item && "question" in item
            ? await knowledgeApi.updateFaq(item.id, data)
            : await knowledgeApi.createFaq(base.id, data);
        setFaqs((current) =>
          item ? current.map((entry) => (entry.id === saved.id ? saved : entry)) : [...current, saved],
        );
      } else if (kind === "product") {
        const data = payload as ProductPayload;
        const saved =
          item && "sku" in item
            ? await knowledgeApi.updateProduct(item.id, data)
            : await knowledgeApi.createProduct(base.id, data);
        setProducts((current) =>
          item ? current.map((entry) => (entry.id === saved.id ? saved : entry)) : [...current, saved],
        );
      } else {
        const data = payload as ServicePayload;
        const saved =
          item && "duration_minutes" in item
            ? await knowledgeApi.updateService(item.id, data)
            : await knowledgeApi.createService(base.id, data);
        setServices((current) =>
          item ? current.map((entry) => (entry.id === saved.id ? saved : entry)) : [...current, saved],
        );
      }
      const refreshedBase = await knowledgeApi.getBase(base.id);
      setBase(refreshedBase);
      setDialog(null);
      setSuccess(item ? "Conteúdo atualizado." : "Conteúdo adicionado.");
    } catch (caught) {
      setError(caught instanceof ApiError ? caught.message : "Falha ao salvar conteúdo.");
    } finally {
      setSaving(false);
    }
  }

  async function toggleItem(kind: KnowledgeItemKind, item: KnowledgeItem) {
    setSaving(true);
    setError("");
    setSuccess("");
    const status = item.status === "active" ? "archived" : "active";
    try {
      if (kind === "policy" && "content" in item) {
        const saved = await knowledgeApi.updatePolicy(item.id, { status });
        setPolicies((current) => current.map((entry) => (entry.id === saved.id ? saved : entry)));
      } else if (kind === "faq" && "question" in item) {
        const saved = await knowledgeApi.updateFaq(item.id, { status });
        setFaqs((current) => current.map((entry) => (entry.id === saved.id ? saved : entry)));
      } else if (kind === "product" && "sku" in item) {
        const saved = await knowledgeApi.updateProduct(item.id, { status });
        setProducts((current) => current.map((entry) => (entry.id === saved.id ? saved : entry)));
      } else if (kind === "service" && "duration_minutes" in item) {
        const saved = await knowledgeApi.updateService(item.id, { status });
        setServices((current) => current.map((entry) => (entry.id === saved.id ? saved : entry)));
      }
      setBase(await knowledgeApi.getBase(baseId));
      setSuccess(status === "active" ? "Conteúdo restaurado." : "Conteúdo arquivado.");
    } catch (caught) {
      setError(caught instanceof ApiError ? caught.message : "Falha ao alterar conteúdo.");
    } finally {
      setSaving(false);
    }
  }

  const kindForTab: Partial<Record<Tab, KnowledgeItemKind>> = {
    policies: "policy",
    faqs: "faq",
    products: "product",
    services: "service",
  };

  return (
    <div className="workspace-page workspace-page--knowledge">
      <Link className="back-link" to="/app/conhecimento">
        <ArrowLeft size={16} /> Voltar para Bases
      </Link>
      {loading && <PageSkeleton rows={6} />}
      {error && <Alert>{error}</Alert>}
      {success && <Alert tone="success">{success}</Alert>}
      {base && (
        <>
          <PageHeader
            eyebrow={`Conhecimento · conteúdo v${base.content_version}`}
            title={base.name}
            description={base.description || "Base sem descrição."}
            actions={
              <>
                {base.is_primary && <StatusBadge tone="success">Principal</StatusBadge>}
                <StatusBadge tone={base.status === "active" ? "success" : "neutral"}>
                  {base.status === "active" ? "Ativa" : "Arquivada"}
                </StatusBadge>
              </>
            }
          />
          {isOwner && (
            <div className="base-actions">
              <button
                className="button button--secondary"
                type="button"
                onClick={() => setEditingBase((current) => !current)}
              >
                <Pencil size={16} /> Editar Base
              </button>
              {baseActive && !base.is_primary && (
                <button
                  className="button button--secondary"
                  disabled={saving}
                  type="button"
                  onClick={() => void markAsPrimary()}
                >
                  <Star size={16} /> Marcar como principal
                </button>
              )}
              <button
                className="button button--secondary"
                disabled={saving}
                type="button"
                onClick={() => void toggleBaseStatus()}
              >
                {base.status === "active" ? <Archive size={16} /> : <RotateCcw size={16} />}
                {base.status === "active" ? "Arquivar Base" : "Restaurar Base"}
              </button>
            </div>
          )}
          {editingBase && (
            <form className="panel base-edit-form" onSubmit={saveBase}>
              <FormField
                label="Nome"
                name="base_name"
                maxLength={255}
                value={baseName}
                onChange={(event) => setBaseName(event.target.value)}
                required
              />
              <label className="form-field">
                <span>Descrição</span>
                <textarea
                  rows={3}
                  maxLength={5000}
                  value={baseDescription}
                  onChange={(event) => setBaseDescription(event.target.value)}
                />
              </label>
              <button className="button button--primary button--fit" disabled={saving}>
                <Save size={16} /> Salvar Base
              </button>
            </form>
          )}
          {!baseActive && (
            <Alert tone="info">
              Esta Base está arquivada. O conteúdo permanece visível, mas mutações,
              processamento e uso por Agents ficam bloqueados até a restauração.
            </Alert>
          )}
          {baseActive &&
            (base.structured_index_status === "queued" ||
              base.structured_index_status === "indexing") && (
              <p className="knowledge-index-status" role="status">
                <RotateCcw size={14} /> Atualizando conhecimento…
              </p>
            )}
          {baseActive && base.structured_index_status === "failed" && (
            <Alert tone="error">
              <div className="knowledge-index-alert">
                <span>
                  Não foi possível atualizar o conhecimento:{" "}
                  {base.structured_index_error ?? "erro desconhecido"}. As respostas usam a
                  busca por palavras até a próxima atualização.
                </span>
                {isOwner && (
                  <button
                    className="button button--secondary button--fit"
                    disabled={saving}
                    type="button"
                    onClick={() => void indexStructuredKnowledge()}
                  >
                    <RotateCcw size={16} /> Tentar novamente
                  </button>
                )}
              </div>
            </Alert>
          )}
          {baseActive &&
            (base.structured_index_status === "pending" ||
              (base.structured_index_status === "ready" &&
                base.structured_index_version !== base.content_version)) && (
              <Alert tone="warning">
                <div className="knowledge-index-alert">
                  <span>
                    Esta Base mudou e precisa reindexar para a busca semântica usar as
                    informações mais recentes.
                  </span>
                  {isOwner && (
                    <button
                      className="button button--secondary button--fit"
                      disabled={saving}
                      type="button"
                      onClick={() => void indexStructuredKnowledge()}
                    >
                      <RotateCcw size={16} /> Reindexar agora
                    </button>
                  )}
                </div>
              </Alert>
            )}
          {baseActive && isOwner && (
            <details className="base-advanced">
              <summary>Configurações avançadas</summary>
              <p>Recria o índice semântico desta Base mesmo que ele pareça atualizado.</p>
              <button
                className="button button--secondary button--fit"
                disabled={saving}
                type="button"
                onClick={() => void indexStructuredKnowledge()}
              >
                <RotateCcw size={16} /> Reindexar agora
              </button>
            </details>
          )}

          <nav className="knowledge-tabs" aria-label="Conteúdo da Base">
            {tabs
              .filter(({ key }) => key !== "onboarding" || base.is_primary)
              .map(({ key, label, icon: Icon }) => (
              <button
                className={tab === key ? "active" : ""}
                key={key}
                type="button"
                onClick={() => setTab(key)}
              >
                <Icon size={16} /> {label}
              </button>
            ))}
          </nav>

          {tab === "onboarding" ? (
            base.is_primary && (
            <section className="panel knowledge-content-panel">
              <EmptyPanel
                icon={<ClipboardList />}
                title="Onboarding da empresa"
                description="O onboarding da empresa fica em Conhecimento → Contar sobre a empresa. Ele preenche o Perfil da Empresa e publica nesta Base principal."
                action={
                  <Link className="button button--primary" to="/app/conhecimento/onboarding">
                    Contar sobre a empresa
                  </Link>
                }
              />
            </section>
            )
          ) : tab === "documents" ? (
            <section className="panel knowledge-content-panel">
              <DocumentsPanel
                baseId={base.id}
                isOwner={isOwner}
                baseActive={baseActive}
              />
            </section>
          ) : (
            <section className="panel knowledge-content-panel">
              <div className="knowledge-content-heading">
                <div>
                  <h2>{tabs.find((entry) => entry.key === tab)?.label}</h2>
                  <p>Itens arquivados não são enviados ao AI Engine.</p>
                </div>
                {isOwner && baseActive && (
                  <button
                    className="button button--primary"
                    type="button"
                    onClick={() => setDialog({ kind: kindForTab[tab]! })}
                  >
                    <Plus size={17} /> Adicionar
                  </button>
                )}
              </div>
              <label className="archive-filter">
                <input
                  type="checkbox"
                  checked={showArchived}
                  onChange={(event) => setShowArchived(event.target.checked)}
                />
                Mostrar itens arquivados
              </label>
              <KnowledgeItems
                tab={tab}
                items={activeItems[tab]}
                isOwner={isOwner}
                baseActive={baseActive}
                onEdit={(item) => setDialog({ kind: kindForTab[tab]!, item })}
                onToggle={(item) => void toggleItem(kindForTab[tab]!, item)}
              />
            </section>
          )}
        </>
      )}

      {dialog && (
        <KnowledgeItemDialog
          kind={dialog.kind}
          item={dialog.item}
          busy={saving}
          onClose={() => !saving && setDialog(null)}
          onSave={(payload) => void saveItem(payload)}
        />
      )}
    </div>
  );
}

function KnowledgeItems({
  tab,
  items,
  isOwner,
  baseActive,
  onEdit,
  onToggle,
}: {
  tab: Exclude<Tab, "documents" | "onboarding">;
  items: Array<Policy | FAQ | Product | Service>;
  isOwner: boolean;
  baseActive: boolean;
  onEdit: (item: KnowledgeItem) => void;
  onToggle: (item: KnowledgeItem) => void;
}) {
  if (!items.length) {
    return (
      <EmptyPanel
        icon={<BookOpen />}
        title="Nenhum conteúdo nesta categoria"
        description="Adicione informações confiáveis para fundamentar as respostas."
      />
    );
  }
  return (
    <div className="knowledge-item-list">
      {items.map((item) => (
        <article className={item.status === "archived" ? "archived" : ""} key={item.id}>
          <div className="knowledge-item-main">
            {tab === "policies" && "content" in item && (
              <>
                <span className="item-order">{item.priority}</span>
                <div>
                  <h3>{item.title}</h3>
                  <p>{item.content}</p>
                  <div className="catalog-meta">
                    <span>{policyCategoryLabels[item.category]}</span>
                  </div>
                </div>
              </>
            )}
            {tab === "faqs" && "question" in item && (
              <div>
                <h3>{item.question}</h3>
                <p>{item.answer}</p>
              </div>
            )}
            {(tab === "products" || tab === "services") && "price_mode" in item && (
              <div>
                <h3>{item.name}</h3>
                <p>{item.description || "Sem descrição."}</p>
                <div className="catalog-meta">
                  <strong>{formatPrice(item)}</strong>
                  <span>{availabilityLabel[item.availability]}</span>
                  {item.category && <span>{item.category}</span>}
                  {"sku" in item && item.sku && <span>SKU {item.sku}</span>}
                  {"duration_minutes" in item && item.duration_minutes && (
                    <span>{item.duration_minutes} min</span>
                  )}
                </div>
              </div>
            )}
          </div>
          <div className="knowledge-item-actions">
            <StatusBadge tone={item.status === "active" ? "success" : "neutral"}>
              {item.status === "active" ? "Ativo" : "Arquivado"}
            </StatusBadge>
            {isOwner && baseActive && (
              <>
                <button type="button" onClick={() => onEdit(item)}>
                  <Pencil size={15} /> Editar
                </button>
                <button type="button" onClick={() => onToggle(item)}>
                  {item.status === "active" ? <Archive size={15} /> : <RotateCcw size={15} />}
                  {item.status === "active" ? "Arquivar" : "Restaurar"}
                </button>
              </>
            )}
          </div>
        </article>
      ))}
    </div>
  );
}

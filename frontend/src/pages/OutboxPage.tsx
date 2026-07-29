import {
  AlertTriangle,
  ArrowRight,
  CheckCircle2,
  Clock3,
  Instagram,
  LoaderCircle,
  RefreshCw,
  RotateCcw,
  Send,
  ShieldCheck,
  UserRound,
} from "lucide-react";
import { useCallback, useEffect, useState } from "react";
import type { ReactNode } from "react";
import { Link } from "react-router-dom";

import { ApiError } from "../api/client";
import { outboxApi } from "../api/outbox";
import type {
  ConversationJobStatus,
  OutboxDeliveryPreview,
  OutboxSummary,
} from "../api/types";
import { useAuth } from "../auth/AuthContext";
import { ConfirmDialog } from "../components/ConfirmDialog";
import { Alert } from "../components/Feedback";
import {
  EmptyPanel,
  PageHeader,
  PageSkeleton,
  StatusBadge,
} from "../components/PageElements";

const statusConfig = {
  pending: { label: "Pendente", tone: "warning" },
  processing: { label: "Processando", tone: "warning" },
  completed: { label: "Concluída", tone: "success" },
  dead_letter: { label: "Falha definitiva", tone: "warning" },
} as const;

const deliveryLabels = {
  received: "Recebida",
  pending: "Aguardando envio",
  sent: "Enviada",
  delivered: "Entregue",
  read: "Lida",
  failed: "Falhou",
  not_applicable: "Não aplicável",
} as const;

const PAGE_SIZE = 20;

type Confirmation = {
  delivery: OutboxDeliveryPreview;
  action: "authorize" | "requeue";
} | null;

function formatDate(value: string | null) {
  if (!value) return "—";
  return new Intl.DateTimeFormat("pt-BR", {
    dateStyle: "short",
    timeStyle: "short",
  }).format(new Date(value));
}

export function OutboxPage() {
  const { user } = useAuth();
  const [summary, setSummary] = useState<OutboxSummary | null>(null);
  const [deliveries, setDeliveries] = useState<OutboxDeliveryPreview[]>([]);
  const [status, setStatus] = useState<ConversationJobStatus | "">("");
  const [search, setSearch] = useState("");
  const [page, setPage] = useState(0);
  const [confirmation, setConfirmation] = useState<Confirmation>(null);
  const [loading, setLoading] = useState(true);
  const [working, setWorking] = useState(false);
  const [error, setError] = useState("");
  const [success, setSuccess] = useState("");
  const isOwner = user?.role === "owner";
  const isManualMode = summary?.delivery_mode === "zernio_manual";

  const load = useCallback(async (quiet = false) => {
    if (!quiet) {
      setLoading(true);
      setError("");
    }
    try {
      const [summaryData, deliveryData] = await Promise.all([
        outboxApi.summary(),
        outboxApi.listDeliveries(status, {
          limit: PAGE_SIZE,
          offset: page * PAGE_SIZE,
          search,
        }),
      ]);
      setSummary(summaryData);
      setDeliveries(deliveryData);
    } catch (caught) {
      if (!quiet) {
        setError(
          caught instanceof ApiError
            ? caught.message
            : "Falha ao carregar o outbox.",
        );
      }
    } finally {
      if (!quiet) setLoading(false);
    }
  }, [page, search, status]);

  useEffect(() => {
    void load();
  }, [load]);

  useEffect(() => {
    const timer = window.setInterval(() => void load(true), 10_000);
    return () => window.clearInterval(timer);
  }, [load]);

  async function execute() {
    if (!confirmation) return;
    setWorking(true);
    setError("");
    setSuccess("");
    try {
      if (confirmation.action === "authorize") {
        await outboxApi.authorize(confirmation.delivery.job_id);
        setSuccess(
          "Entrega autorizada e encaminhada ao worker. Atualize para acompanhar o resultado.",
        );
      } else {
        await outboxApi.requeue(confirmation.delivery.job_id);
        setSuccess("Job devolvido à fila com as tentativas reiniciadas.");
      }
      setConfirmation(null);
      setPage(0);
      await load();
    } catch (caught) {
      setError(
        caught instanceof ApiError
          ? caught.message
          : "Não foi possível concluir a operação.",
      );
    } finally {
      setWorking(false);
    }
  }

  return (
    <div className="workspace-page workspace-page--outbox">
      <PageHeader
        eyebrow="Operação protegida"
        title="Entregas do outbox"
        description="Revise respostas enfileiradas e acompanhe o resultado sem acessar credenciais ou IDs externos."
        actions={
          <button
            className="button button--secondary"
            type="button"
            onClick={() => void load()}
          >
            <RefreshCw size={17} /> Atualizar
          </button>
        }
      />
      {summary?.delivery_mode === "zernio_auto" ? (
        <Alert tone="success">
          Envio automático ativo. Novas respostas são despachadas pelo worker
          sem autorização individual; esta tela permanece para auditoria.
        </Alert>
      ) : (
        <Alert tone="info">
          Autorizar não altera as flags do ambiente. A ação somente funciona
          quando o modo manual Zernio e o envio já estiverem habilitados no
          backend.
        </Alert>
      )}
      {!isOwner && (
        <Alert tone="info">
          Operators podem auditar as entregas. Somente o Owner autoriza ou
          reprocessa.
        </Alert>
      )}
      {error && <Alert>{error}</Alert>}
      {success && <Alert tone="success">{success}</Alert>}

      {summary && (
        <section className="outbox-summary" aria-label="Resumo do outbox">
          <Summary icon={<Clock3 />} label="Pendentes" value={summary.pending} />
          <Summary
            icon={<LoaderCircle />}
            label="Processando"
            value={summary.processing}
          />
          <Summary
            icon={<CheckCircle2 />}
            label="Concluídas"
            value={summary.completed}
          />
          <Summary
            icon={<AlertTriangle />}
            label="Dead-letter"
            value={summary.dead_letter}
            alert={summary.dead_letter > 0}
          />
        </section>
      )}

      <section className="panel outbox-toolbar">
        <label htmlFor="outbox-search">
          Buscar
          <input
            id="outbox-search"
            value={search}
            onChange={(event) => {
              setPage(0);
              setSearch(event.target.value);
            }}
            placeholder="Cliente, canal ou mensagem"
          />
        </label>
        <label htmlFor="outbox-status">
          Estado do job
          <select
            id="outbox-status"
            value={status}
            onChange={(event) => {
              setPage(0);
              setStatus(event.target.value as ConversationJobStatus | "");
            }}
          >
            <option value="">Todos</option>
            {Object.entries(statusConfig).map(([value, config]) => (
              <option value={value} key={value}>
                {config.label}
              </option>
            ))}
          </select>
        </label>
        {(status || search) && (
          <button
            className="button button--secondary"
            type="button"
            onClick={() => {
              setPage(0);
              setStatus("");
              setSearch("");
            }}
          >
            Limpar filtros
          </button>
        )}
        <span>
          Página {page + 1} · {deliveries.length} entrega
          {deliveries.length === 1 ? "" : "s"} exibida
          {deliveries.length === 1 ? "" : "s"}
        </span>
      </section>

      {loading ? (
        <PageSkeleton rows={6} />
      ) : deliveries.length === 0 ? (
        <section className="panel">
          <EmptyPanel
            icon={<Send />}
            title="Nenhuma entrega neste filtro"
            description="As respostas humanas e automáticas enfileiradas aparecerão aqui."
          />
        </section>
      ) : (
        <section className="outbox-list" aria-label="Entregas">
          {deliveries.map((delivery) => {
            const config = statusConfig[delivery.status];
            return (
              <article className="outbox-card" key={delivery.job_id}>
                <header>
                  <div>
                    <span className="platform-icon">
                      <Instagram size={19} />
                    </span>
                    <div>
                      <strong>
                        {delivery.customer_display_name || "Cliente sem nome"}
                      </strong>
                      <small>{delivery.channel_name}</small>
                    </div>
                  </div>
                  <StatusBadge tone={config.tone}>{config.label}</StatusBadge>
                </header>
                <blockquote>{delivery.message_content}</blockquote>
                <dl>
                  <div>
                    <dt>Autoria</dt>
                    <dd>
                      <UserRound size={13} />
                      {delivery.author_name ||
                        (delivery.sender_type === "agent"
                          ? "Funcionário Virtual"
                          : "Sistema")}
                    </dd>
                  </div>
                  <div>
                    <dt>Mensagem</dt>
                    <dd>{deliveryLabels[delivery.message_delivery_status]}</dd>
                  </div>
                  <div>
                    <dt>Tentativas</dt>
                    <dd>
                      {delivery.attempts}/{delivery.max_attempts}
                    </dd>
                  </div>
                  <div>
                    <dt>Criada em</dt>
                    <dd>{formatDate(delivery.created_at)}</dd>
                  </div>
                </dl>
                {delivery.delivery_authorized_at && (
                  <p className="outbox-authorization">
                    <ShieldCheck size={14} />
                    Autorizada em {formatDate(delivery.delivery_authorized_at)}
                  </p>
                )}
                {delivery.last_error_code && (
                  <p className="outbox-error">
                    <AlertTriangle size={14} />
                    {delivery.last_error_code}
                  </p>
                )}
                <footer>
                  <Link to={`/app/conversas/${delivery.conversation_id}`}>
                    Abrir conversa <ArrowRight size={14} />
                  </Link>
                  {isOwner &&
                    isManualMode &&
                    delivery.status === "pending" &&
                    !delivery.delivery_authorized_at && (
                      <button
                        className="button button--primary"
                        type="button"
                        onClick={() =>
                          setConfirmation({ delivery, action: "authorize" })
                        }
                      >
                        <ShieldCheck size={16} /> Revisar e autorizar
                      </button>
                    )}
                  {isOwner && delivery.status === "dead_letter" && (
                    <button
                      className="button button--secondary"
                      type="button"
                      onClick={() =>
                        setConfirmation({ delivery, action: "requeue" })
                      }
                    >
                      <RotateCcw size={16} /> Reprocessar
                    </button>
                  )}
                </footer>
              </article>
            );
          })}
        </section>
      )}

      {!loading && deliveries.length > 0 && (
        <nav className="outbox-pagination" aria-label="Paginação do outbox">
          <button
            className="button button--secondary"
            type="button"
            disabled={page === 0}
            onClick={() => setPage((current) => Math.max(0, current - 1))}
          >
            Anterior
          </button>
          <span>
            Mostrando {page * PAGE_SIZE + 1}-
            {page * PAGE_SIZE + deliveries.length}
          </span>
          <button
            className="button button--secondary"
            type="button"
            disabled={deliveries.length < PAGE_SIZE}
            onClick={() => setPage((current) => current + 1)}
          >
            Próxima
          </button>
        </nav>
      )}

      <ConfirmDialog
        open={confirmation !== null}
        title={
          confirmation?.action === "authorize"
            ? "Autorizar esta entrega?"
            : "Reprocessar esta entrega?"
        }
        description={
          confirmation?.action === "authorize"
            ? `Revise o texto antes de confirmar: “${
                confirmation.delivery.message_content.length > 180
                  ? `${confirmation.delivery.message_content.slice(0, 180)}…`
                  : confirmation.delivery.message_content
              }”`
            : "As tentativas serão zeradas e o job voltará para a fila. Use somente após entender a falha anterior."
        }
        confirmLabel={
          confirmation?.action === "authorize"
            ? "Autorizar entrega"
            : "Reprocessar"
        }
        busy={working}
        onCancel={() => setConfirmation(null)}
        onConfirm={() => void execute()}
      />
    </div>
  );
}

function Summary({
  icon,
  label,
  value,
  alert = false,
}: {
  icon: ReactNode;
  label: string;
  value: number;
  alert?: boolean;
}) {
  return (
    <article className={alert ? "outbox-metric outbox-metric--alert" : "outbox-metric"}>
      <span>{icon}</span>
      <div>
        <strong>{value}</strong>
        <small>{label}</small>
      </div>
    </article>
  );
}

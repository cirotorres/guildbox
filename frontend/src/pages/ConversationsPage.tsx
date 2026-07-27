import {
  ArrowRight,
  Bot,
  Filter,
  Instagram,
  MessageCircle,
  RefreshCw,
  Search,
  ShieldAlert,
  UserRound,
} from "lucide-react";
import { useCallback, useEffect, useMemo, useState } from "react";
import { Link } from "react-router-dom";

import { channelsApi } from "../api/channels";
import { ApiError } from "../api/client";
import { conversationsApi } from "../api/conversations";
import type {
  Channel,
  Conversation,
  ConversationStatus,
  Customer,
} from "../api/types";
import { Alert } from "../components/Feedback";
import {
  EmptyPanel,
  PageHeader,
  PageSkeleton,
  StatusBadge,
} from "../components/PageElements";

const statuses: Record<
  ConversationStatus,
  { label: string; tone: "success" | "warning" | "neutral" }
> = {
  open: { label: "Com IA", tone: "success" },
  waiting_human: { label: "Aguardando humano", tone: "warning" },
  human_active: { label: "Atendimento humano", tone: "warning" },
  closed: { label: "Encerrada", tone: "neutral" },
};

function formatDate(value: string) {
  return new Intl.DateTimeFormat("pt-BR", {
    day: "2-digit",
    month: "short",
    hour: "2-digit",
    minute: "2-digit",
  }).format(new Date(value));
}

export function ConversationsPage() {
  const [conversations, setConversations] = useState<Conversation[]>([]);
  const [customers, setCustomers] = useState<Customer[]>([]);
  const [channels, setChannels] = useState<Channel[]>([]);
  const [status, setStatus] = useState<ConversationStatus | "">("");
  const [channelId, setChannelId] = useState("");
  const [search, setSearch] = useState("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  const loadMetadata = useCallback(async () => {
    try {
      const [customerItems, channelItems] = await Promise.all([
        conversationsApi.listCustomers(),
        channelsApi.list(),
      ]);
      setCustomers(customerItems);
      setChannels(channelItems);
    } catch (caught) {
      setError(
        caught instanceof ApiError
          ? caught.message
          : "Falha ao carregar os filtros da Inbox.",
      );
    }
  }, []);

  const loadConversations = useCallback(async () => {
    setLoading(true);
    setError("");
    try {
      setConversations(await conversationsApi.list({ status, channelId }));
    } catch (caught) {
      setError(
        caught instanceof ApiError
          ? caught.message
          : "Falha ao carregar as conversas.",
      );
    } finally {
      setLoading(false);
    }
  }, [channelId, status]);

  useEffect(() => {
    void loadMetadata();
  }, [loadMetadata]);

  useEffect(() => {
    void loadConversations();
  }, [loadConversations]);

  const customerById = useMemo(
    () => new Map(customers.map((customer) => [customer.id, customer])),
    [customers],
  );
  const visibleConversations = useMemo(() => {
    const term = search.trim().toLocaleLowerCase("pt-BR");
    if (!term) return conversations;
    return conversations.filter((conversation) => {
      const customer = customerById.get(conversation.customer_id);
      return [
        customer?.display_name,
        conversation.channel_name_snapshot,
        conversation.agent_name_snapshot,
        conversation.assigned_user_name_snapshot,
      ].some((value) => value?.toLocaleLowerCase("pt-BR").includes(term));
    });
  }, [conversations, customerById, search]);

  return (
    <div className="workspace-page workspace-page--inbox">
      <PageHeader
        eyebrow="Inbox operacional"
        title="Conversas"
        description="Acompanhe atendimentos reais, identifique handoffs e assuma quando necessário."
        actions={
          <button
            className="button button--secondary"
            type="button"
            onClick={() => void loadConversations()}
          >
            <RefreshCw size={17} /> Atualizar
          </button>
        }
      />
      <Alert tone="info">
        Esta etapa permite consultar e controlar o atendimento. O envio de
        resposta humana será liberado somente após existir o endpoint seguro no
        backend.
      </Alert>
      {error && <Alert>{error}</Alert>}

      <section className="inbox-summary" aria-label="Resumo das conversas carregadas">
        {(Object.keys(statuses) as ConversationStatus[]).map((itemStatus) => (
          <button
            className={status === itemStatus ? "active" : ""}
            type="button"
            key={itemStatus}
            onClick={() => setStatus(status === itemStatus ? "" : itemStatus)}
          >
            <strong>
              {conversations.filter((item) => item.status === itemStatus).length}
            </strong>
            <span>{statuses[itemStatus].label}</span>
          </button>
        ))}
      </section>

      <section className="panel inbox-filters" aria-label="Filtros de conversas">
        <label>
          <Search size={17} />
          <input
            type="search"
            value={search}
            placeholder="Buscar cliente, canal ou funcionário"
            onChange={(event) => setSearch(event.target.value)}
          />
        </label>
        <label>
          <Filter size={17} />
          <select
            aria-label="Filtrar por estado"
            value={status}
            onChange={(event) =>
              setStatus(event.target.value as ConversationStatus | "")
            }
          >
            <option value="">Todos os estados</option>
            {Object.entries(statuses).map(([value, config]) => (
              <option value={value} key={value}>
                {config.label}
              </option>
            ))}
          </select>
        </label>
        <label>
          <Instagram size={17} />
          <select
            aria-label="Filtrar por canal"
            value={channelId}
            onChange={(event) => setChannelId(event.target.value)}
          >
            <option value="">Todos os canais</option>
            {channels.map((channel) => (
              <option value={channel.id} key={channel.id}>
                {channel.name}
              </option>
            ))}
          </select>
        </label>
      </section>

      {loading ? (
        <PageSkeleton rows={6} />
      ) : visibleConversations.length === 0 ? (
        <section className="panel">
          <EmptyPanel
            icon={<MessageCircle />}
            title="Nenhuma conversa encontrada"
            description={
              conversations.length === 0
                ? "As conversas reais aparecerão aqui quando o canal receber mensagens."
                : "Tente remover a busca ou alterar os filtros selecionados."
            }
          />
        </section>
      ) : (
        <section className="conversation-list" aria-label="Lista de conversas">
          {visibleConversations.map((conversation) => {
            const customer = customerById.get(conversation.customer_id);
            const statusConfig = statuses[conversation.status];
            return (
              <Link
                className={`conversation-row${
                  conversation.status === "waiting_human"
                    ? " conversation-row--urgent"
                    : ""
                }`}
                to={`/app/conversas/${conversation.id}`}
                key={conversation.id}
              >
                <span className="conversation-avatar">
                  {conversation.status === "waiting_human" ? (
                    <ShieldAlert />
                  ) : (
                    <UserRound />
                  )}
                </span>
                <div className="conversation-identity">
                  <strong>{customer?.display_name || "Cliente sem nome"}</strong>
                  <span>
                    <Instagram size={14} /> {conversation.channel_name_snapshot}
                  </span>
                </div>
                <div className="conversation-agent">
                  <Bot size={16} />
                  <span>{conversation.agent_name_snapshot}</span>
                </div>
                <div className="conversation-assignment">
                  <small>Responsável</small>
                  <span>
                    {conversation.assigned_user_name_snapshot || "Automação"}
                  </span>
                </div>
                <div className="conversation-state">
                  <StatusBadge tone={statusConfig.tone}>
                    {statusConfig.label}
                  </StatusBadge>
                  <small>{formatDate(conversation.last_message_at)}</small>
                </div>
                <ArrowRight size={18} />
              </Link>
            );
          })}
        </section>
      )}
    </div>
  );
}

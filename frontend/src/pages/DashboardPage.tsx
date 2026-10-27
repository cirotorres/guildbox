import {
  AlertTriangle,
  ArrowRight,
  Bot,
  BookOpen,
  CheckCircle2,
  ChevronRight,
  Instagram,
  MessageCircle,
  MoreHorizontal,
  Plus,
  RefreshCw,
} from "lucide-react";
import { useCallback, useEffect, useMemo, useState } from "react";
import { Link } from "react-router-dom";

import { ApiError } from "../api/client";
import { loadDashboard } from "../api/dashboard";
import type {
  Agent,
  Channel,
  Company,
  Conversation,
  OutboxSummary,
} from "../api/types";
import { useAuth } from "../auth/AuthContext";
import { Alert, InlineLoader } from "../components/Feedback";
import { AgentAvatar } from "../features/agents/agentAvatars";

interface DashboardData {
  company: Company;
  channels: Channel[];
  agents: Agent[];
  conversations: Conversation[];
  outbox: OutboxSummary;
}

const agentStatus = {
  active: { label: "Ativo", className: "success" },
  paused: { label: "Pausado", className: "warning" },
};

function greetingName(name?: string) {
  return name?.trim().split(/\s+/)[0] || "por aqui";
}

function formatDate(value: string) {
  return new Intl.DateTimeFormat("pt-BR", {
    day: "2-digit",
    month: "short",
    hour: "2-digit",
    minute: "2-digit",
  }).format(new Date(value));
}

export function DashboardPage() {
  const { user } = useAuth();
  const isOwner = user?.role === "owner";
  const [data, setData] = useState<DashboardData | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  const refresh = useCallback(async () => {
    setLoading(true);
    setError("");
    try {
      setData(await loadDashboard());
    } catch (caught) {
      setError(caught instanceof ApiError ? caught.message : "Falha ao carregar o painel.");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void refresh();
  }, [refresh]);

  const waitingHuman = useMemo(
    () => data?.conversations.filter((item) => item.status === "waiting_human") ?? [],
    [data],
  );

  return (
    <div className="dashboard">
      <header className="dashboard-header">
        <div>
          <p className="eyebrow">{data?.company.name ?? "Seu espaço de trabalho"}</p>
          <h1>Olá, {greetingName(user?.name)}!</h1>
          <p>Acompanhe a base real da sua operação enquanto configuramos os próximos módulos.</p>
          <Link className="inline-action" to="/app/conhecimento/onboarding">
            Contar sobre a empresa
          </Link>
        </div>
        <button className="icon-button" type="button" onClick={() => void refresh()}>
          <RefreshCw size={19} />
          <span>Atualizar</span>
        </button>
      </header>

      {error && (
        <Alert>
          {error}{" "}
          <button className="inline-action" type="button" onClick={() => void refresh()}>
            Tentar novamente
          </button>
        </Alert>
      )}
      {loading && <InlineLoader label="Carregando dados da operação" />}

      {data && (
        <>
          {waitingHuman.length > 0 && (
            <section className="handoff-notice">
              <AlertTriangle />
              <div>
                <strong>
                  {waitingHuman.length} conversa{waitingHuman.length > 1 ? "s" : ""} aguardando
                  atendimento humano
                </strong>
                <p>Abra a Inbox para assumir ou acompanhar o atendimento.</p>
              </div>
              <Link className="button button--secondary" to="/app/conversas">
                Ver conversas
              </Link>
            </section>
          )}

          <section className="dashboard-grid">
            <div className="panel panel--wide">
              <div className="section-heading">
                <div>
                  <h2>Seus canais</h2>
                  <p>Gerencie os canais conectados e os funcionários responsáveis.</p>
                </div>
                <Link className="phase-label" to="/app/canais">
                  Gerenciar canais
                </Link>
              </div>
              <div className="channel-grid">
                {data.channels.map((channel) => {
                  const agent = data.agents.find(
                    (candidate) => candidate.channel_id === channel.id,
                  );
                  const channelReady = channel.is_linked && channel.is_active;
                  const agentReady = agent?.status === "active";
                  const isReady = channelReady && agentReady;
                  const status =
                    channel.connection_status === "needs_reconnect"
                      ? { label: "Reconectar", tone: "warning" }
                      : isReady
                        ? { label: "Ativo", tone: "success" }
                        : channel.is_linked || agent
                          ? { label: "Pausado", tone: "warning" }
                          : { label: "Não conectado", tone: "neutral" };

                  return (
                    <article
                      className={`channel-card${isReady ? " channel-card--active" : ""}`}
                      key={channel.id}
                    >
                      <div className="card-title">
                        <span className="platform-icon">
                          <Instagram size={22} />
                        </span>
                        <div>
                          <strong>{channel.name}</strong>
                          <small>
                            {channel.external_username
                              ? `@${channel.external_username.replace(/^@/, "")}`
                              : "Instagram"}
                          </small>
                        </div>
                      </div>

                      <span className={`status status--${status.tone}`}>
                        {status.label}
                      </span>

                      <div className="channel-assignee">
                        {agent ? (
                          <AgentAvatar avatarId={agent.avatar_id} name={agent.name} />
                        ) : (
                          <span>
                            <Bot size={18} />
                          </span>
                        )}
                        <div>
                          <strong>{agent?.name ?? "Nenhum funcionário"}</strong>
                          <small>
                            {agent?.objective ?? "Adicione um funcionário ao canal"}
                          </small>
                        </div>
                      </div>

                      <div className="channel-activity">
                        <p>
                          <span
                            className={`channel-activity__dot${
                              isReady ? " channel-activity__dot--online" : ""
                            }${
                              channelReady && agent && !agentReady
                                ? " channel-activity__dot--paused"
                                : ""
                            }`}
                          />
                          {isReady
                            ? "Pronto para atender"
                            : channel.is_linked || agent
                              ? "Atendimento pausado"
                              : "Aguardando conexão"}
                        </p>
                        <small>
                          {channel.connection_updated_at
                            ? `Atualizado ${formatDate(channel.connection_updated_at)}`
                            : "Ainda sem atividade externa"}
                        </small>
                      </div>

                      <Link
                        className="channel-card__manage"
                        to={`/app/canais/${channel.id}`}
                      >
                        Gerenciar canal
                        <ArrowRight size={18} />
                      </Link>
                    </article>
                  );
                })}

                <Link className="channel-add-card" to="/app/canais">
                  <span>
                    <Plus size={28} />
                  </span>
                  <strong>Adicionar novo canal</strong>
                  <small>Instagram, WhatsApp e mais em breve.</small>
                </Link>
              </div>
            </div>

            <aside className="panel summary-card">
              <div className="section-heading">
                <div>
                  <h2>Resumo atual</h2>
                  <p>Contagens sem estimativas.</p>
                </div>
              </div>
              <SummaryLine
                icon={<MessageCircle />}
                label="Conversas registradas"
                value={data.conversations.length}
              />
              <SummaryLine
                icon={<AlertTriangle />}
                label="Aguardando humano"
                value={waitingHuman.length}
                alert={waitingHuman.length > 0}
              />
              <SummaryLine
                icon={<Bot />}
                label="Funcionários cadastrados"
                value={data.agents.length}
              />
              <SummaryLine
                icon={<CheckCircle2 />}
                label="Falhas no outbox"
                value={data.outbox.dead_letter}
                alert={data.outbox.dead_letter > 0}
              />
              <Link className="approval-link" to="/app/operacao/outbox">
                Abrir operação do outbox <ChevronRight size={13} />
              </Link>
            </aside>
          </section>

          <section className="panel">
            <div className="section-heading">
              <div>
                <h2>Funcionários Virtuais</h2>
                <p>Sua equipe trabalhando para atender seus clientes 24/7.</p>
              </div>
              <Link className="phase-label" to="/app/funcionarios">
                Ver todos os funcionários
              </Link>
            </div>
            {data.agents.length === 0 ? (
              <EmptyState
                icon={<Bot />}
                title="Nenhum funcionário virtual"
                text="Após cadastrar um canal, a F3 permitirá configurar e testar seu primeiro funcionário."
              />
            ) : (
              <div className="agent-list">
                {data.agents.slice(0, 5).map((agent, index) => {
                  const status = agentStatus[agent.status];
                  const channel = data.channels.find((item) => item.id === agent.channel_id);
                  return (
                    <article className="agent-row" key={agent.id}>
                      <span className="agent-row-avatar">
                        <AgentAvatar avatarId={agent.avatar_id} name={agent.name} />
                        <span
                          className={`agent-row-avatar__dot agent-row-avatar__dot--${status.className}`}
                        />
                      </span>
                      <div className="agent-main">
                        <div className="agent-main__title">
                          <strong>{agent.name}</strong>
                          <span>{index === 0 ? "Padrão" : "Especialista"}</span>
                        </div>
                        <small>{agent.objective}</small>
                      </div>
                      <span className="agent-row-status">
                        <span className={`status status--${status.className}`}>
                          {status.label}
                        </span>
                        <small>{channel?.name ?? "Canal indisponível"}</small>
                      </span>
                      <span className="agent-row-activity">
                        <strong>
                          {agent.status === "active" ? "Atendendo agora" : "Última atividade"}
                        </strong>
                        <small>
                          {agent.status === "active"
                            ? "Monitorando conversas"
                            : `Atualizado ${formatDate(agent.updated_at)}`}
                        </small>
                      </span>
                      <Link
                        aria-label={`Abrir ${agent.name}`}
                        className="agent-row-menu"
                        to={`/app/funcionarios/${agent.id}`}
                      >
                        <MoreHorizontal size={18} />
                      </Link>
                    </article>
                  );
                })}
                {isOwner && (
                  <Link className="agent-add-row" to="/app/funcionarios/novo">
                    <span>
                      <Plus size={26} />
                    </span>
                    <div>
                      <strong>Adicionar novo funcionário</strong>
                      <small>Crie um novo funcionário virtual para sua equipe.</small>
                    </div>
                  </Link>
                )}
              </div>
            )}
          </section>

          <section className="quick-grid" aria-label="Próximos módulos">
            <QuickCard
              icon={<BookOpen />}
              title="Conhecimento"
              text="Bases, regras, FAQ, catálogo e documentos."
              phase="F4"
            />
            <QuickCard
              icon={<MessageCircle />}
              title="Conversas"
              text="Histórico, handoff e acompanhamento humano."
              phase="F5"
            />
            <QuickCard
              icon={<Bot />}
              title="Playground"
              text="Teste respostas antes de ativar um funcionário."
              phase="F3"
            />
          </section>
        </>
      )}
    </div>
  );
}

function EmptyState({
  icon,
  title,
  text,
}: {
  icon: React.ReactNode;
  title: string;
  text: string;
}) {
  return (
    <div className="empty-state">
      <span>{icon}</span>
      <div>
        <strong>{title}</strong>
        <p>{text}</p>
      </div>
    </div>
  );
}

function SummaryLine({
  icon,
  label,
  value,
  alert = false,
}: {
  icon: React.ReactNode;
  label: string;
  value: number;
  alert?: boolean;
}) {
  return (
    <div className={`summary-line${alert ? " summary-line--alert" : ""}`}>
      <span>{icon}</span>
      <p>{label}</p>
      <strong>{value}</strong>
    </div>
  );
}

function QuickCard({
  icon,
  title,
  text,
  phase,
}: {
  icon: React.ReactNode;
  title: string;
  text: string;
  phase: string;
}) {
  return (
    <article className="quick-card">
      <span>{icon}</span>
      <div>
        <small>{phase}</small>
        <strong>{title}</strong>
        <p>{text}</p>
      </div>
      <ChevronRight size={19} />
    </article>
  );
}

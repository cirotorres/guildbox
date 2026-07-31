import { ArrowRight, Bot, Plus, RadioTower } from "lucide-react";
import { useCallback, useEffect, useMemo, useState } from "react";
import { Link, useLocation } from "react-router-dom";

import { agentsApi } from "../api/agents";
import { ApiError } from "../api/client";
import { channelsApi } from "../api/channels";
import type { Agent, Channel } from "../api/types";
import { useAuth } from "../auth/AuthContext";
import { Alert } from "../components/Feedback";
import {
  EmptyPanel,
  PageHeader,
  PageSkeleton,
  StatusBadge,
} from "../components/PageElements";
import { AgentAvatar } from "../features/agents/agentAvatars";

export function AgentsPage() {
  const { user } = useAuth();
  const location = useLocation();
  const [agents, setAgents] = useState<Agent[]>([]);
  const [channels, setChannels] = useState<Channel[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const success = (location.state as { success?: string } | null)?.success;
  const isOwner = user?.role === "owner";

  const load = useCallback(async () => {
    setLoading(true);
    setError("");
    try {
      const [agentList, channelList] = await Promise.all([
        agentsApi.list(),
        channelsApi.list(),
      ]);
      setAgents(agentList);
      setChannels(channelList);
    } catch (caught) {
      setError(
        caught instanceof ApiError
          ? caught.message
          : "Falha ao carregar Funcionários Virtuais.",
      );
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  const channelsById = useMemo(
    () => new Map(channels.map((channel) => [channel.id, channel])),
    [channels],
  );

  return (
    <div className="workspace-page">
      <PageHeader
        eyebrow="Funcionários Virtuais"
        title="Sua equipe de atendimento"
        description="Configure identidade, agenda, conhecimento e teste respostas antes da ativação."
        actions={
          isOwner ? (
            <Link className="button button--primary" to="/app/funcionarios/novo">
              <Plus size={18} /> Novo funcionário
            </Link>
          ) : undefined
        }
      />
      {success && <Alert tone="success">{success}</Alert>}
      {error && (
        <Alert>
          {error}{" "}
          <button className="inline-action" type="button" onClick={() => void load()}>
            Tentar novamente
          </button>
        </Alert>
      )}
      {loading ? (
        <PageSkeleton rows={4} />
      ) : agents.length === 0 ? (
        <section className="panel">
          <EmptyPanel
            icon={<Bot />}
            title="Nenhum Funcionário Virtual"
            description={
              channels.length === 0
                ? "Primeiro cadastre um canal Instagram para receber um Funcionário Virtual."
                : isOwner
                  ? "Crie o primeiro funcionário e teste sua configuração no Playground."
                  : "O proprietário ainda não criou Funcionários Virtuais."
            }
            action={
              isOwner ? (
                <Link
                  className="button button--primary"
                  to={channels.length ? "/app/funcionarios/novo" : "/app/canais/novo"}
                >
                  {channels.length ? "Criar funcionário" : "Cadastrar canal"}
                </Link>
              ) : undefined
            }
          />
        </section>
      ) : (
        <section className="agent-management-grid">
          {agents.map((agent) => {
            const channel = channelsById.get(agent.channel_id);
            return (
              <article className="agent-management-card" key={agent.id}>
                <div className="agent-management-card__header">
                  <AgentAvatar
                    avatarId={agent.avatar_id}
                    className="agent-avatar--large"
                    name={agent.name}
                  />
                  <div>
                    <h2>{agent.name}</h2>
                    <p>
                      <RadioTower size={13} />
                      {channel?.name ?? "Canal indisponível"}
                    </p>
                  </div>
                  <StatusBadge tone={agent.status === "active" ? "success" : "warning"}>
                    {agent.status === "active" ? "Ativo" : "Pausado"}
                  </StatusBadge>
                </div>
                <p className="agent-objective">{agent.objective}</p>
                <dl className="agent-card-meta">
                  <div>
                    <dt>Tom</dt>
                    <dd>{agent.communication_tone}</dd>
                  </div>
                  <div>
                    <dt>Agenda</dt>
                    <dd>
                      {Object.keys(agent.weekly_schedule).length === 0
                        ? "24/7"
                        : `${agent.timezone}`}
                    </dd>
                  </div>
                  <div>
                    <dt>Configuração</dt>
                    <dd>Versão {agent.config_version}</dd>
                  </div>
                </dl>
                <Link
                  className="management-card__link"
                  to={`/app/funcionarios/${agent.id}`}
                >
                  {isOwner ? "Configurar funcionário" : "Ver e propor alterações"}
                  <ArrowRight size={17} />
                </Link>
              </article>
            );
          })}
        </section>
      )}
    </div>
  );
}

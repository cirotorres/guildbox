import { Check, ClipboardCheck, Clock3, X } from "lucide-react";
import { useCallback, useEffect, useMemo, useState } from "react";
import { Link } from "react-router-dom";

import { agentsApi } from "../api/agents";
import { ApiError } from "../api/client";
import { knowledgeApi } from "../api/knowledge";
import type {
  Agent,
  AgentChangeRequest,
  AgentChangeRequestStatus,
  KnowledgeBase,
} from "../api/types";
import { useAuth } from "../auth/AuthContext";
import { Alert } from "../components/Feedback";
import {
  EmptyPanel,
  PageHeader,
  PageSkeleton,
  StatusBadge,
} from "../components/PageElements";

const fieldLabels: Record<string, string> = {
  name: "Nome",
  objective: "Objetivo",
  personality: "Personalidade",
  communication_tone: "Tom de comunicação",
  behavior_rules: "Regras de comportamento",
  timezone: "Fuso horário",
  weekly_schedule: "Agenda semanal",
  outside_hours_behavior: "Fora do horário",
  outside_hours_message: "Mensagem fora do horário",
  knowledge_base_ids: "Bases de Conhecimento",
};

function formatDate(value: string) {
  return new Intl.DateTimeFormat("pt-BR", {
    day: "2-digit",
    month: "short",
    hour: "2-digit",
    minute: "2-digit",
  }).format(new Date(value));
}

function displayValue(
  key: string,
  value: unknown,
  basesById: Map<string, KnowledgeBase>,
) {
  if (key === "knowledge_base_ids" && Array.isArray(value)) {
    if (!value.length) return "Remover todas as Bases";
    return value.map((id) => basesById.get(String(id))?.name ?? "Base indisponível").join(", ");
  }
  if (key === "behavior_rules" && Array.isArray(value)) return value.join(" · ");
  if (key === "weekly_schedule") {
    return Object.keys((value as Record<string, unknown>) ?? {}).length
      ? "Horários personalizados"
      : "Disponível 24/7";
  }
  if (value === null) return "Sem mensagem";
  return String(value).replaceAll("_", " ");
}

export function ApprovalsPage() {
  const { user } = useAuth();
  const [requests, setRequests] = useState<AgentChangeRequest[]>([]);
  const [agents, setAgents] = useState<Agent[]>([]);
  const [bases, setBases] = useState<KnowledgeBase[]>([]);
  const [filter, setFilter] = useState<AgentChangeRequestStatus | "all">("pending");
  const [notes, setNotes] = useState<Record<string, string>>({});
  const [reviewingId, setReviewingId] = useState("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [success, setSuccess] = useState("");
  const isOwner = user?.role === "owner";

  const load = useCallback(async () => {
    setLoading(true);
    setError("");
    try {
      const [requestList, agentList, baseList] = await Promise.all([
        agentsApi.listChangeRequests(),
        agentsApi.list(),
        knowledgeApi.listBases(),
      ]);
      setRequests(requestList);
      setAgents(agentList);
      setBases(baseList);
    } catch (caught) {
      setError(caught instanceof ApiError ? caught.message : "Falha ao carregar propostas.");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  const agentsById = useMemo(
    () => new Map(agents.map((agent) => [agent.id, agent])),
    [agents],
  );
  const basesById = useMemo(
    () => new Map(bases.map((base) => [base.id, base])),
    [bases],
  );
  const visibleRequests = requests.filter(
    (request) => filter === "all" || request.status === filter,
  );

  async function review(
    request: AgentChangeRequest,
    decision: "approve" | "reject",
  ) {
    const note = notes[request.id]?.trim();
    if (decision === "reject" && !note) {
      setError("Informe o motivo da rejeição.");
      return;
    }
    setReviewingId(request.id);
    setError("");
    setSuccess("");
    try {
      const reviewed = await agentsApi.reviewChangeRequest(
        request.id,
        decision,
        note,
      );
      setRequests((current) =>
        current.map((item) => (item.id === reviewed.id ? reviewed : item)),
      );
      setSuccess(
        decision === "approve"
          ? "Proposta aprovada e configuração publicada."
          : "Proposta rejeitada.",
      );
    } catch (caught) {
      setError(caught instanceof ApiError ? caught.message : "Falha ao revisar proposta.");
    } finally {
      setReviewingId("");
    }
  }

  return (
    <div className="workspace-page">
      <PageHeader
        eyebrow="Governança"
        title={isOwner ? "Aprovação de alterações" : "Minhas propostas"}
        description={
          isOwner
            ? "Revise mudanças propostas por Operadores antes de publicá-las."
            : "Acompanhe o estado das alterações enviadas ao proprietário."
        }
      />
      {error && <Alert>{error}</Alert>}
      {success && <Alert tone="success">{success}</Alert>}
      <div className="filter-tabs" role="tablist" aria-label="Filtrar propostas">
        {(["pending", "approved", "rejected", "all"] as const).map((status) => (
          <button
            className={filter === status ? "active" : ""}
            key={status}
            type="button"
            onClick={() => setFilter(status)}
          >
            {status === "pending"
              ? "Pendentes"
              : status === "approved"
                ? "Aprovadas"
                : status === "rejected"
                  ? "Rejeitadas"
                  : "Todas"}
          </button>
        ))}
      </div>
      {loading ? (
        <PageSkeleton rows={4} />
      ) : visibleRequests.length === 0 ? (
        <section className="panel">
          <EmptyPanel
            icon={<ClipboardCheck />}
            title="Nenhuma proposta neste estado"
            description={
              isOwner
                ? "As alterações enviadas por Operadores aparecerão aqui."
                : "Você ainda não enviou propostas com este estado."
            }
          />
        </section>
      ) : (
        <div className="approval-list">
          {visibleRequests.map((request) => {
            const agent = agentsById.get(request.agent_id);
            return (
              <article className="panel approval-card" key={request.id}>
                <header>
                  <div>
                    <span className="approval-icon">
                      <ClipboardCheck />
                    </span>
                    <div>
                      <h2>{agent?.name ?? "Funcionário indisponível"}</h2>
                      <p>
                        Proposta por {request.requested_by_name} ·{" "}
                        {formatDate(request.created_at)}
                      </p>
                    </div>
                  </div>
                  <StatusBadge
                    tone={
                      request.status === "approved"
                        ? "success"
                        : request.status === "pending"
                          ? "warning"
                          : "neutral"
                    }
                  >
                    {request.status === "approved"
                      ? "Aprovada"
                      : request.status === "pending"
                        ? "Pendente"
                        : "Rejeitada"}
                  </StatusBadge>
                </header>
                <div className="change-summary">
                  {Object.entries(request.proposed_changes).map(([key, value]) => (
                    <div key={key}>
                      <dt>{fieldLabels[key] ?? key}</dt>
                      <dd>{displayValue(key, value, basesById)}</dd>
                    </div>
                  ))}
                </div>
                <div className="approval-meta">
                  <Clock3 size={14} />
                  Baseada na configuração v{request.base_config_version}
                  {request.reviewed_by_name && (
                    <span>
                      · Revisada por {request.reviewed_by_name}
                      {request.review_note ? `: ${request.review_note}` : ""}
                    </span>
                  )}
                </div>
                {isOwner && request.status === "pending" && (
                  <div className="review-box">
                    <label>
                      Nota da revisão
                      <textarea
                        rows={2}
                        maxLength={2000}
                        placeholder="Obrigatória para rejeitar; opcional para aprovar."
                        value={notes[request.id] ?? ""}
                        onChange={(event) =>
                          setNotes((current) => ({
                            ...current,
                            [request.id]: event.target.value,
                          }))
                        }
                      />
                    </label>
                    <div>
                      <button
                        className="button button--secondary"
                        disabled={reviewingId === request.id}
                        type="button"
                        onClick={() => void review(request, "reject")}
                      >
                        <X size={17} /> Rejeitar
                      </button>
                      <button
                        className="button button--primary"
                        disabled={reviewingId === request.id}
                        type="button"
                        onClick={() => void review(request, "approve")}
                      >
                        <Check size={17} />
                        {reviewingId === request.id ? "Revisando…" : "Aprovar e publicar"}
                      </button>
                    </div>
                  </div>
                )}
                <Link
                  className="approval-link"
                  to={`/app/funcionarios/${request.agent_id}`}
                >
                  Ver configuração publicada
                </Link>
              </article>
            );
          })}
        </div>
      )}
    </div>
  );
}

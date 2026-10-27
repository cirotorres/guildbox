import {
  ArrowLeft,
  Beaker,
  ClipboardCheck,
  Pause,
  Play,
  RadioTower,
  Save,
  Trash2,
} from "lucide-react";
import {
  useCallback,
  useEffect,
  useLayoutEffect,
  useMemo,
  useState,
  type FormEvent,
} from "react";
import { Link, useLocation, useNavigate, useParams } from "react-router-dom";

import { agentsApi } from "../api/agents";
import { ApiError } from "../api/client";
import { channelsApi } from "../api/channels";
import { companiesApi } from "../api/companies";
import { knowledgeApi } from "../api/knowledge";
import type {
  Agent,
  AgentChangeRequest,
  Channel,
  KnowledgeBase,
} from "../api/types";
import { useAuth } from "../auth/AuthContext";
import { ConfirmDialog } from "../components/ConfirmDialog";
import { Alert } from "../components/Feedback";
import { PageHeader, PageSkeleton, StatusBadge } from "../components/PageElements";
import { AgentAvatar } from "../features/agents/agentAvatars";
import { AgentForm, type AgentFormStep } from "../features/agents/AgentForm";
import {
  agentToDraft,
  applyOnboardingBehavior,
  changedConfiguration,
  validateAgentDraft,
  type AgentDraft,
} from "../features/agents/agentForm";
import { KnowledgeBasesSelector } from "../features/agents/KnowledgeBasesSelector";
import { useAgentOnboarding } from "../features/agents/useAgentOnboarding";

// Passos que mais afetam a qualidade da resposta; orientam, não bloqueiam.
const ACTIVATION_STEPS = ["company_profile", "offers", "playground_tested", "knowledge_indexed"];

export function AgentDetailPage() {
  const { agentId = "" } = useParams();
  const { user } = useAuth();
  const location = useLocation();
  const navigate = useNavigate();
  const [agent, setAgent] = useState<Agent | null>(null);
  const [channel, setChannel] = useState<Channel | null>(null);
  const [channels, setChannels] = useState<Channel[]>([]);
  const [draft, setDraft] = useState<AgentDraft | null>(null);
  const [bases, setBases] = useState<KnowledgeBase[]>([]);
  const [selectedBaseIds, setSelectedBaseIds] = useState<string[]>([]);
  const [publishedBaseIds, setPublishedBaseIds] = useState<string[]>([]);
  const [requests, setRequests] = useState<AgentChangeRequest[]>([]);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [changingStatus, setChangingStatus] = useState(false);
  const [deleting, setDeleting] = useState(false);
  const [confirmDelete, setConfirmDelete] = useState(false);
  const [activationWarning, setActivationWarning] = useState<string | null>(null);
  const [error, setError] = useState("");
  const [success, setSuccess] = useState(
    (location.state as { success?: string } | null)?.success ?? "",
  );
  const isOwner = user?.role === "owner";
  const [step, setStep] = useState<AgentFormStep>(1);
  const [prefilledRunId, setPrefilledRunId] = useState<string | null>(null);
  const [appliedRunId, setAppliedRunId] = useState<string | null>(null);
  // Só o Owner aplica o comportamento do onboarding (change request não aceita).
  const { behaviorSection, suggestions, pendingRun } = useAgentOnboarding(isOwner);

  // Antes do paint, para nenhum clique enviar o draft sem as respostas.
  useLayoutEffect(() => {
    if (!isOwner || !pendingRun || !agent || prefilledRunId === pendingRun.id) return;
    setDraft(applyOnboardingBehavior(agentToDraft(agent), pendingRun.answers));
    setPrefilledRunId(pendingRun.id);
  }, [agent, isOwner, pendingRun, prefilledRunId]);

  const load = useCallback(async () => {
    setLoading(true);
    setError("");
    try {
      const [agentResult, baseList, linkedBases, changeRequests, channelList] =
        await Promise.all([
          agentsApi.get(agentId),
          knowledgeApi.listBases(),
          agentsApi.listKnowledgeBases(agentId),
          agentsApi.listChangeRequests({ agentId }),
          channelsApi.list(),
        ]);
      const linkedIds = linkedBases.map((base) => base.id);
      setAgent(agentResult);
      setDraft(agentToDraft(agentResult));
      setChannels(channelList);
      setBases(baseList);
      setSelectedBaseIds(linkedIds);
      setPublishedBaseIds(linkedIds);
      setRequests(changeRequests);
      setChannel(
        channelList.find((candidate) => candidate.id === agentResult.channel_id) ?? null,
      );
    } catch (caught) {
      setError(
        caught instanceof ApiError ? caught.message : "Falha ao carregar funcionário.",
      );
    } finally {
      setLoading(false);
    }
  }, [agentId]);

  useEffect(() => {
    void load();
  }, [load]);

  const pendingRequest = useMemo(
    () => requests.find((request) => request.status === "pending"),
    [requests],
  );

  function toggleBase(baseId: string) {
    setSelectedBaseIds((current) =>
      current.includes(baseId)
        ? current.filter((currentId) => currentId !== baseId)
        : [...current, baseId],
    );
  }

  async function submit(event: FormEvent) {
    event.preventDefault();
    if (!agent || !draft) return;
    const validation = validateAgentDraft(draft);
    if (validation) {
      setError(validation);
      return;
    }
    const changes = changedConfiguration(agent, draft);
    const basesChanged =
      [...selectedBaseIds].sort().join(",") !== [...publishedBaseIds].sort().join(",");
    const applyRun =
      isOwner && prefilledRunId && prefilledRunId !== appliedRunId ? prefilledRunId : null;
    if (!Object.keys(changes).length && !basesChanged && !applyRun) {
      setError("Nenhuma alteração foi feita.");
      return;
    }

    setSaving(true);
    setError("");
    setSuccess("");
    try {
      if (isOwner) {
        let updatedAgent = agent;
        if (Object.keys(changes).length || applyRun) {
          updatedAgent = await agentsApi.update(agent.id, {
            ...changes,
            ...(applyRun ? { apply_onboarding_run_id: applyRun } : {}),
          });
          if (applyRun) setAppliedRunId(applyRun);
        }
        if (basesChanged) {
          const linked = await agentsApi.replaceKnowledgeBases(
            agent.id,
            selectedBaseIds,
          );
          const linkedIds = linked.map((base) => base.id);
          setSelectedBaseIds(linkedIds);
          setPublishedBaseIds(linkedIds);
        }
        setAgent(updatedAgent);
        setDraft(agentToDraft(updatedAgent));
        setSuccess("Configuração publicada.");
      } else {
        const request = await agentsApi.createChangeRequest(agent.id, {
          ...changes,
          ...(basesChanged ? { knowledge_base_ids: selectedBaseIds } : {}),
        });
        setRequests((current) => [request, ...current]);
        setDraft(agentToDraft(agent));
        setSelectedBaseIds(publishedBaseIds);
        setSuccess("Proposta enviada ao proprietário. A configuração publicada não mudou.");
      }
    } catch (caught) {
      setError(
        caught instanceof ApiError ? caught.message : "Falha ao salvar configuração.",
      );
    } finally {
      setSaving(false);
    }
  }

  async function createPrimaryBase() {
    setSaving(true);
    setError("");
    try {
      const created = await knowledgeApi.createPrimaryBase();
      setBases((current) =>
        current.some((base) => base.id === created.id) ? current : [...current, created],
      );
      setSelectedBaseIds((current) =>
        current.includes(created.id) ? current : [...current, created.id],
      );
    } catch (caught) {
      setError(caught instanceof ApiError ? caught.message : "Falha ao criar a Base principal.");
    } finally {
      setSaving(false);
    }
  }

  async function requestStatusChange() {
    if (!agent) return;
    if (agent.status !== "active") {
      try {
        const readiness = await companiesApi.readiness();
        if (readiness.level === "incomplete" || readiness.level === "testable") {
          const pending = readiness.steps
            .filter((step) => ACTIVATION_STEPS.includes(step.code) && step.status !== "done")
            .map((step) => step.title);
          setActivationWarning(
            `${pending.length ? `Ainda faltam: ${pending.join(", ")}. ` : ""}` +
              "Você pode ativar mesmo assim.",
          );
          return;
        }
      } catch {
        // Sem a prontidão, segue o fluxo normal: o checklist só orienta.
      }
    }
    await toggleStatus();
  }

  async function toggleStatus() {
    if (!agent) return;
    setActivationWarning(null);
    setChangingStatus(true);
    setError("");
    setSuccess("");
    try {
      const updated =
        agent.status === "active"
          ? await agentsApi.pause(agent.id)
          : await agentsApi.activate(agent.id);
      setAgent(updated);
      setSuccess(
        updated.status === "active"
          ? "Funcionário Virtual ativado."
          : "Funcionário Virtual pausado.",
      );
    } catch (caught) {
      setError(caught instanceof ApiError ? caught.message : "Falha ao alterar status.");
    } finally {
      setChangingStatus(false);
    }
  }

  async function remove() {
    if (!agent) return;
    setDeleting(true);
    try {
      await agentsApi.remove(agent.id);
      navigate("/app/funcionarios", {
        replace: true,
        state: { success: "Funcionário Virtual removido." },
      });
    } catch (caught) {
      setError(caught instanceof ApiError ? caught.message : "Falha ao remover.");
      setDeleting(false);
      setConfirmDelete(false);
    }
  }

  return (
    <div className="workspace-page workspace-page--agent-form">
      <Link className="back-link" to="/app/funcionarios">
        <ArrowLeft size={16} /> Voltar para funcionários
      </Link>
      {loading && <PageSkeleton rows={6} />}
      {error && <Alert>{error}</Alert>}
      {success && <Alert tone="success">{success}</Alert>}
      {agent && draft && (
        <>
          <PageHeader
            eyebrow="Funcionário Virtual"
            title={agent.name}
            description={
              isOwner
                ? "Edite e publique a configuração deste funcionário."
                : "Ajustes são enviados como proposta para aprovação do proprietário."
            }
            actions={
              <StatusBadge tone={agent.status === "active" ? "success" : "warning"}>
                {agent.status === "active" ? "Ativo" : "Pausado"}
              </StatusBadge>
            }
          />

          <section className="agent-control-bar">
            <div>
              <AgentAvatar
                avatarId={agent.avatar_id}
                className="agent-avatar--large"
                name={agent.name}
              />
              <div>
                <strong>{agent.name}</strong>
                <p>
                  <RadioTower size={13} /> {channel?.name ?? "Canal indisponível"}
                  <span>·</span> configuração v{agent.config_version}
                </p>
              </div>
            </div>
            <div>
              <Link
                className="button button--secondary"
                to={`/app/funcionarios/${agent.id}/playground`}
              >
                <Beaker size={17} /> Abrir Playground
              </Link>
              <button
                className={`button ${
                  agent.status === "active" ? "button--secondary" : "button--primary"
                }`}
                disabled={changingStatus}
                type="button"
                onClick={() => void requestStatusChange()}
              >
                {agent.status === "active" ? <Pause size={17} /> : <Play size={17} />}
                {changingStatus
                  ? "Atualizando…"
                  : agent.status === "active"
                    ? "Pausar"
                    : "Ativar"}
              </button>
            </div>
          </section>

          {!channel?.is_active && (
            <Alert tone="info">
              O registro do canal está desabilitado. O backend permite alterar o
              estado do funcionário, mas o canal precisa ser revisado para operação real.
            </Alert>
          )}
          {pendingRequest && (
            <Alert tone="info">
              Existe uma proposta pendente para este funcionário.{" "}
              <Link to="/app/aprovacoes">Acompanhar proposta</Link>
            </Alert>
          )}

          <form onSubmit={submit}>
            <AgentForm
              draft={draft}
              channels={channels}
              showChannel={isOwner}
              disabled={saving}
              step={step}
              onStepChange={setStep}
              behaviorSection={behaviorSection}
              suggestions={suggestions}
              prefilledFromOnboarding={Boolean(prefilledRunId) && prefilledRunId !== appliedRunId}
              knowledgeSection={
                <KnowledgeBasesSelector
                  bases={bases}
                  selectedIds={selectedBaseIds}
                  disabled={saving || Boolean(!isOwner && pendingRequest)}
                  onToggle={toggleBase}
                  onCreatePrimary={isOwner ? () => void createPrimaryBase() : undefined}
                />
              }
              onChange={setDraft}
            />

            <div className="sticky-form-actions">
              <p>
                {isOwner
                  ? "Alterações são publicadas imediatamente."
                  : pendingRequest
                    ? "Revise a proposta pendente antes de enviar outra."
                    : "Sua proposta não altera o atendimento até ser aprovada."}
              </p>
              <div>
                <button
                  className="button button--primary"
                  disabled={saving || Boolean(!isOwner && pendingRequest)}
                >
                  {isOwner ? <Save size={17} /> : <ClipboardCheck size={17} />}
                  {saving
                    ? "Salvando…"
                    : isOwner
                      ? "Publicar configuração"
                      : "Enviar proposta"}
                </button>
              </div>
            </div>
          </form>

          {isOwner && (
            <section className="danger-zone">
              <div>
                <h2>Remover Funcionário Virtual</h2>
                <p>Esta ação remove a configuração e seus vínculos.</p>
              </div>
              <button
                className="button button--danger"
                type="button"
                onClick={() => setConfirmDelete(true)}
              >
                <Trash2 size={17} /> Remover funcionário
              </button>
            </section>
          )}
        </>
      )}

      <ConfirmDialog
        open={activationWarning !== null}
        title="A operação ainda não está completa"
        description={activationWarning ?? ""}
        confirmLabel="Ativar mesmo assim"
        busy={changingStatus}
        onCancel={() => !changingStatus && setActivationWarning(null)}
        onConfirm={() => void toggleStatus()}
      />

      <ConfirmDialog
        open={confirmDelete}
        title="Remover este Funcionário Virtual?"
        description="A configuração, as propostas e os vínculos de conhecimento poderão ser removidos permanentemente."
        confirmLabel="Remover funcionário"
        busy={deleting}
        onCancel={() => !deleting && setConfirmDelete(false)}
        onConfirm={() => void remove()}
      />
    </div>
  );
}

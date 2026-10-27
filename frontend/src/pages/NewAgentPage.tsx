import { ArrowLeft, Bot } from "lucide-react";
import { useEffect, useLayoutEffect, useState, type FormEvent } from "react";
import { Link, useNavigate, useSearchParams } from "react-router-dom";

import { agentsApi } from "../api/agents";
import { ApiError } from "../api/client";
import { channelsApi } from "../api/channels";
import { companiesApi } from "../api/companies";
import { knowledgeApi } from "../api/knowledge";
import type { Channel, KnowledgeBase } from "../api/types";
import { Alert } from "../components/Feedback";
import { EmptyPanel, PageHeader, PageSkeleton } from "../components/PageElements";
import { AgentForm, type AgentFormStep } from "../features/agents/AgentForm";
import {
  applyOnboardingBehavior,
  draftToCreatePayload,
  emptyAgentDraft,
  validateAgentDraft,
} from "../features/agents/agentForm";
import { KnowledgeBasesSelector } from "../features/agents/KnowledgeBasesSelector";
import { useAgentOnboarding } from "../features/agents/useAgentOnboarding";

export function NewAgentPage() {
  const [params] = useSearchParams();
  const navigate = useNavigate();
  const [channels, setChannels] = useState<Channel[]>([]);
  const [bases, setBases] = useState<KnowledgeBase[]>([]);
  const [selectedBaseIds, setSelectedBaseIds] = useState<string[]>([]);
  const [draft, setDraft] = useState(() => emptyAgentDraft(params.get("channel") ?? ""));
  const [step, setStep] = useState<AgentFormStep>(1);
  const [prefilledRunId, setPrefilledRunId] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState("");
  const { behaviorSection, suggestions, pendingRun } = useAgentOnboarding(true);

  useEffect(() => {
    Promise.all([channelsApi.list(), knowledgeApi.listBases()])
      .then(([channelList, baseList]) => {
        setChannels(channelList);
        setBases(baseList);
        setSelectedBaseIds(baseList.filter((base) => base.is_primary).map((base) => base.id));
        if (channelList.length === 1)
          setDraft((current) =>
            current.channelId ? current : { ...current, channelId: channelList[0].id },
          );
      })
      .catch((caught) =>
        setError(caught instanceof ApiError ? caught.message : "Falha ao carregar canais."),
      )
      .finally(() => setLoading(false));
  }, []);

  // Respostas de comportamento do onboarding publicado entram uma única vez,
  // antes do paint: um clique no intervalo enviaria o draft sem elas.
  useLayoutEffect(() => {
    if (!pendingRun || prefilledRunId === pendingRun.id) return;
    setDraft((current) => applyOnboardingBehavior(current, pendingRun.answers));
    setPrefilledRunId(pendingRun.id);
  }, [pendingRun, prefilledRunId]);

  function toggleBase(baseId: string) {
    setSelectedBaseIds((current) =>
      current.includes(baseId) ? current.filter((id) => id !== baseId) : [...current, baseId],
    );
  }

  // Aponta para o próximo passo do checklist em vez de um texto fixo.
  async function creationMessage() {
    const fallback =
      "Funcionário Virtual criado pausado. Teste no Playground antes de ativar.";
    try {
      const readiness = await companiesApi.readiness();
      const next = readiness.steps.find((step) => step.code === readiness.next_step_code);
      return next ? `Funcionário Virtual criado pausado. Próximo passo: ${next.title}.` : fallback;
    } catch {
      return fallback;
    }
  }

  async function submit(event: FormEvent) {
    event.preventDefault();
    const validation = validateAgentDraft(draft);
    if (validation) {
      setError(validation);
      return;
    }
    setSubmitting(true);
    setError("");
    try {
      const agent = await agentsApi.create({
        ...draftToCreatePayload(draft),
        // Sem Bases cadastradas, o backend associa (e cria) a Base principal.
        ...(bases.length ? { knowledge_base_ids: selectedBaseIds } : {}),
        ...(prefilledRunId ? { apply_onboarding_run_id: prefilledRunId } : {}),
      });
      navigate(`/app/funcionarios/${agent.id}`, {
        replace: true,
        state: { success: await creationMessage() },
      });
    } catch (caught) {
      setError(caught instanceof ApiError ? caught.message : "Falha ao criar funcionário.");
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <div className="workspace-page workspace-page--agent-form">
      <Link className="back-link" to="/app/funcionarios">
        <ArrowLeft size={16} /> Voltar para funcionários
      </Link>
      <PageHeader
        eyebrow="Novo Funcionário Virtual"
        title="Configure o novo funcionário"
        description="Três etapas: identidade, comportamento e conhecimento. O funcionário nasce pausado."
      />
      {error && <Alert>{error}</Alert>}
      {loading ? (
        <PageSkeleton rows={5} />
      ) : channels.length === 0 ? (
        <section className="panel">
          <EmptyPanel
            icon={<Bot />}
            title="É necessário cadastrar um canal"
            description="Todo Funcionário Virtual pertence a um canal de atendimento."
            action={
              <Link className="button button--primary" to="/app/canais/novo">
                Cadastrar canal
              </Link>
            }
          />
        </section>
      ) : (
        <form onSubmit={submit}>
          <AgentForm
            draft={draft}
            channels={channels}
            showChannel
            disabled={submitting}
            step={step}
            onStepChange={setStep}
            behaviorSection={behaviorSection}
            suggestions={suggestions}
            prefilledFromOnboarding={Boolean(prefilledRunId)}
            knowledgeSection={
              <KnowledgeBasesSelector
                bases={bases}
                selectedIds={selectedBaseIds}
                disabled={submitting}
                onToggle={toggleBase}
              />
            }
            onChange={setDraft}
          />
          <div className="sticky-form-actions">
            <p>O funcionário será criado no estado Pausado.</p>
            <div>
              <Link className="button button--secondary" to="/app/funcionarios">
                Cancelar
              </Link>
              <button className="button button--primary" disabled={submitting}>
                {submitting ? "Criando…" : "Criar Funcionário Virtual"}
              </button>
            </div>
          </div>
        </form>
      )}
    </div>
  );
}

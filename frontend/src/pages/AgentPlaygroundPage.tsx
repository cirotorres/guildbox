import { ArrowLeft, Beaker, Bot, BookOpen, Send, ShieldAlert, UserRound } from "lucide-react";
import { useEffect, useState, type FormEvent } from "react";
import { Link, useParams } from "react-router-dom";

import { agentsApi } from "../api/agents";
import { aiApi } from "../api/ai";
import { ApiError } from "../api/client";
import type { Agent, PlaygroundResponse } from "../api/types";
import { Alert } from "../components/Feedback";
import { PageHeader, PageSkeleton } from "../components/PageElements";
import { AgentAvatar } from "../features/agents/agentAvatars";

interface Exchange {
  question: string;
  result: PlaygroundResponse;
}

const warningLabels: Record<string, string> = {
  insufficient_knowledge: "Conhecimento insuficiente para uma resposta segura.",
  human_offer_pending: "O Agent ofereceu chamar um atendente humano.",
  human_offer_accepted: "O cliente aceitou atendimento humano.",
  human_offer_declined: "O cliente recusou atendimento humano.",
  human_requested: "O cliente solicitou atendimento humano.",
  appointment_guardrail: "Agenda protegida contra simulação pelo modelo.",
  provider_unavailable: "O provedor de IA está indisponível.",
  answer_validation_failed: "A resposta não passou pela validação de segurança.",
};

const sourceLabels: Record<string, string> = {
  company_rule: "Regra",
  product: "Produto",
  service: "Serviço",
  faq: "FAQ",
  document: "Documento",
};

export function AgentPlaygroundPage() {
  const { agentId = "" } = useParams();
  const [agent, setAgent] = useState<Agent | null>(null);
  const [message, setMessage] = useState("");
  const [exchanges, setExchanges] = useState<Exchange[]>([]);
  const [loading, setLoading] = useState(true);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    agentsApi
      .get(agentId)
      .then(setAgent)
      .catch((caught) =>
        setError(caught instanceof ApiError ? caught.message : "Falha ao carregar agente."),
      )
      .finally(() => setLoading(false));
  }, [agentId]);

  async function submit(event: FormEvent) {
    event.preventDefault();
    if (!message.trim()) return;
    setSubmitting(true);
    setError("");
    const question = message.trim();
    try {
      const result = await aiApi.playground(agentId, question);
      setExchanges((current) => [...current, { question, result }]);
      setMessage("");
    } catch (caught) {
      setError(caught instanceof ApiError ? caught.message : "Falha ao executar teste.");
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <div className="workspace-page workspace-page--playground">
      <Link className="back-link" to={`/app/funcionarios/${agentId}`}>
        <ArrowLeft size={16} /> Voltar para configuração
      </Link>
      {loading && <PageSkeleton rows={4} />}
      {error && <Alert>{error}</Alert>}
      {agent && (
        <>
          <PageHeader
            eyebrow="Playground seguro"
            title={`Teste ${agent.name}`}
            description="Simule perguntas usando a configuração e o conhecimento publicados."
          />
          <Alert tone="info">
            As mensagens desta tela não são persistidas em Conversas e nunca são
            enviadas ao Instagram.
          </Alert>
          <section className="playground-shell">
            <div className="playground-context">
              <AgentAvatar
                avatarId={agent.avatar_id}
                className="agent-avatar--large"
                name={agent.name}
              />
              <div>
                <strong>{agent.name}</strong>
                <p>{agent.objective}</p>
              </div>
              <span className={`status status--${agent.status === "active" ? "success" : "warning"}`}>
                {agent.status === "active" ? "Ativo" : "Pausado"}
              </span>
            </div>

            <div className="playground-messages" aria-live="polite">
              {exchanges.length === 0 && (
                <div className="playground-empty">
                  <Beaker />
                  <h2>Faça a primeira pergunta</h2>
                  <p>
                    Verifique resposta, fontes utilizadas, warnings e necessidade
                    de atendimento humano antes de ativar.
                  </p>
                </div>
              )}
              {exchanges.map((exchange, index) => (
                <div className="playground-exchange" key={`${exchange.question}-${index}`}>
                  <article className="message-bubble message-bubble--user">
                    <span>
                      <UserRound />
                    </span>
                    <div>
                      <small>Pergunta de teste</small>
                      <p>{exchange.question}</p>
                    </div>
                  </article>
                  <article className="message-bubble message-bubble--agent">
                    <span>
                      <Bot />
                    </span>
                    <div>
                      <small>Resposta simulada</small>
                      <p>{exchange.result.answer}</p>
                      {exchange.result.needs_human && (
                        <div className="human-warning">
                          <ShieldAlert size={16} />
                          Esta resposta recomenda atendimento humano.
                        </div>
                      )}
                    </div>
                  </article>
                  {exchange.result.warnings.length > 0 && (
                    <div className="playground-warnings">
                      {exchange.result.warnings.map((warning) => (
                        <span key={warning}>
                          <ShieldAlert size={14} />
                          {warningLabels[warning] ?? warning}
                        </span>
                      ))}
                    </div>
                  )}
                  {exchange.result.sources.length > 0 && (
                    <details className="source-panel">
                      <summary>
                        <BookOpen size={16} />
                        {exchange.result.sources.length} fonte
                        {exchange.result.sources.length === 1 ? "" : "s"} utilizada
                        {exchange.result.sources.length === 1 ? "" : "s"}
                      </summary>
                      <div>
                        {exchange.result.sources.map((source) => (
                          <article key={`${source.kind}-${source.source_id}`}>
                            <span>{sourceLabels[source.kind] ?? source.kind}</span>
                            <strong>{source.title}</strong>
                            <small>{source.knowledge_base_name}</small>
                            <p>{source.excerpt}</p>
                            {source.score !== null && (
                              <small>Similaridade: {Math.round(source.score * 100)}%</small>
                            )}
                          </article>
                        ))}
                      </div>
                    </details>
                  )}
                </div>
              ))}
            </div>

            <form className="playground-composer" onSubmit={submit}>
              <label htmlFor="playground-message">Mensagem de teste</label>
              <div>
                <textarea
                  id="playground-message"
                  maxLength={2000}
                  rows={3}
                  value={message}
                  placeholder="Ex.: Qual o valor e a disponibilidade do serviço?"
                  disabled={submitting}
                  onChange={(event) => setMessage(event.target.value)}
                  onKeyDown={(event) => {
                    if (event.key === "Enter" && !event.shiftKey) {
                      event.preventDefault();
                      event.currentTarget.form?.requestSubmit();
                    }
                  }}
                />
                <button
                  className="button button--primary"
                  disabled={submitting || !message.trim()}
                >
                  <Send size={17} />
                  {submitting ? "Testando…" : "Testar resposta"}
                </button>
              </div>
              <small>Enter envia · Shift + Enter quebra a linha</small>
            </form>
          </section>
        </>
      )}
    </div>
  );
}

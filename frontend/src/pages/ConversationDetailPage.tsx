import {
  ArrowLeft,
  Bot,
  BookOpen,
  CheckCircle2,
  CircleUserRound,
  Clock3,
  Instagram,
  LoaderCircle,
  LockKeyhole,
  MessageCircle,
  RefreshCw,
  RotateCcw,
  Send,
  ShieldAlert,
  UserCheck,
  UserRound,
  UserRoundX,
  XCircle,
} from "lucide-react";
import {
  useCallback,
  useEffect,
  useMemo,
  useRef,
  useState,
  type FormEvent,
} from "react";
import { Link, useParams } from "react-router-dom";

import { ApiError } from "../api/client";
import { conversationsApi } from "../api/conversations";
import type {
  Conversation,
  ConversationMessage,
  Customer,
  MessageDeliveryStatus,
} from "../api/types";
import { useAuth } from "../auth/AuthContext";
import { ConfirmDialog } from "../components/ConfirmDialog";
import { Alert } from "../components/Feedback";
import { EmptyPanel, PageSkeleton, StatusBadge } from "../components/PageElements";

const statusLabels = {
  open: ["Com IA", "success"],
  waiting_human: ["Aguardando humano", "warning"],
  human_active: ["Atendimento humano", "warning"],
  closed: ["Encerrada", "neutral"],
} as const;

const deliveryLabels: Record<MessageDeliveryStatus, string> = {
  received: "Recebida",
  pending: "Pendente",
  sent: "Enviada",
  delivered: "Entregue",
  read: "Lida",
  failed: "Falhou",
  not_applicable: "Interna",
};

const warningLabels: Record<string, string> = {
  insufficient_knowledge: "Conhecimento insuficiente",
  human_offer_pending: "Oferta de atendimento humano",
  human_offer_accepted: "Atendimento humano aceito",
  human_offer_declined: "Atendimento humano recusado",
  human_requested: "Atendimento humano solicitado",
  appointment_guardrail: "Agenda protegida",
  provider_unavailable: "Provedor de IA indisponível",
  answer_validation_failed: "Resposta reprovada pela validação",
};

type ConfirmAction = "close" | "reopen" | "reset" | null;

function formatDate(value: string) {
  return new Intl.DateTimeFormat("pt-BR", {
    dateStyle: "short",
    timeStyle: "short",
  }).format(new Date(value));
}

function sourceText(source: Record<string, unknown>, key: string) {
  return typeof source[key] === "string" ? String(source[key]) : "";
}

export function ConversationDetailPage() {
  const { conversationId = "" } = useParams();
  const { user } = useAuth();
  const [conversation, setConversation] = useState<Conversation | null>(null);
  const [customer, setCustomer] = useState<Customer | null>(null);
  const [messages, setMessages] = useState<ConversationMessage[]>([]);
  const [handoffOpen, setHandoffOpen] = useState(false);
  const [handoffReason, setHandoffReason] = useState("");
  const [reply, setReply] = useState("");
  const [replyRequestId, setReplyRequestId] = useState("");
  const [confirmAction, setConfirmAction] = useState<ConfirmAction>(null);
  const [loading, setLoading] = useState(true);
  const [working, setWorking] = useState("");
  const [error, setError] = useState("");
  const [success, setSuccess] = useState("");
  const messagesEndRef = useRef<HTMLDivElement | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    setError("");
    try {
      const current = await conversationsApi.get(conversationId);
      const [customerItem, messageItems] = await Promise.all([
        conversationsApi.getCustomer(current.customer_id),
        conversationsApi.listMessages(conversationId),
      ]);
      setConversation(current);
      setCustomer(customerItem);
      setMessages(messageItems);
    } catch (caught) {
      setError(
        caught instanceof ApiError
          ? caught.message
          : "Falha ao carregar a conversa.",
      );
    } finally {
      setLoading(false);
    }
  }, [conversationId]);

  useEffect(() => {
    void load();
  }, [load]);

  useEffect(() => {
    if (loading || messages.length === 0) return;
    const frame = window.requestAnimationFrame(() => {
      messagesEndRef.current?.scrollIntoView({ block: "end" });
    });
    return () => window.cancelAnimationFrame(frame);
  }, [loading, messages.length, conversationId]);

  useEffect(() => {
    const awaitingReceipt = messages.some(
      (message) =>
        message.direction === "outbound" &&
        ["pending", "sent", "delivered"].includes(message.delivery_status),
    );
    if (!awaitingReceipt) return;
    const timer = window.setInterval(() => {
      void conversationsApi
        .listMessages(conversationId)
        .then(setMessages)
        .catch(() => undefined);
    }, 8_000);
    return () => window.clearInterval(timer);
  }, [conversationId, messages]);

  async function runAction(
    action:
      | "claim"
      | "release"
      | "resumeAi"
      | "close"
      | "reopen"
      | "resetMemory",
    successMessage: string,
  ) {
    setWorking(action);
    setError("");
    setSuccess("");
    try {
      const updated = await conversationsApi[action](conversationId);
      setConversation(updated);
      setSuccess(successMessage);
      setConfirmAction(null);
    } catch (caught) {
      setError(
        caught instanceof ApiError ? caught.message : "Não foi possível concluir a ação.",
      );
    } finally {
      setWorking("");
    }
  }

  async function requestHandoff(event: FormEvent) {
    event.preventDefault();
    if (!handoffReason.trim()) return;
    setWorking("handoff");
    setError("");
    try {
      const updated = await conversationsApi.requestHandoff(
        conversationId,
        handoffReason.trim(),
      );
      setConversation(updated);
      setHandoffOpen(false);
      setHandoffReason("");
      setSuccess("Atendimento humano solicitado.");
    } catch (caught) {
      setError(
        caught instanceof ApiError ? caught.message : "Falha ao solicitar handoff.",
      );
    } finally {
      setWorking("");
    }
  }

  async function sendReply(event: FormEvent) {
    event.preventDefault();
    const content = reply.trim();
    if (!content) return;
    const requestId = replyRequestId || crypto.randomUUID();
    setReplyRequestId(requestId);
    setWorking("reply");
    setError("");
    setSuccess("");
    try {
      const result = await conversationsApi.reply(
        conversationId,
        content,
        requestId,
      );
      setMessages((current) =>
        current.some((message) => message.id === result.message.id)
          ? current
          : [...current, result.message],
      );
      setReply("");
      setReplyRequestId("");
      setSuccess(
        result.created
          ? "Resposta registrada e enfileirada para entrega."
          : "A tentativa anterior já havia sido registrada; nenhuma duplicata foi criada.",
      );
    } catch (caught) {
      setError(
        caught instanceof ApiError
          ? caught.message
          : "Não foi possível enfileirar a resposta.",
      );
    } finally {
      setWorking("");
    }
  }

  const isOwner = user?.role === "owner";
  const isAssignedToMe = conversation?.assigned_user_id === user?.id;
  const canRelease =
    conversation?.status === "human_active" && (isOwner || isAssignedToMe);
  const canResumeAi =
    conversation?.status !== "open" &&
    conversation?.status !== "closed" &&
    (isOwner || isAssignedToMe);
  const canReply =
    conversation?.status === "human_active" && isAssignedToMe;
  const canClose =
    conversation?.status !== "closed" &&
    (isOwner ||
      conversation?.status !== "human_active" ||
      isAssignedToMe);
  const groupedMessages = useMemo(() => messages, [messages]);

  if (loading) {
    return (
      <div className="workspace-page">
        <PageSkeleton rows={8} />
      </div>
    );
  }

  if (!conversation) {
    return (
      <div className="workspace-page workspace-page--center">
        <MessageCircle />
        <h1>Conversa indisponível</h1>
        {error && <Alert>{error}</Alert>}
        <Link className="button button--secondary" to="/app/conversas">
          Voltar para Inbox
        </Link>
      </div>
    );
  }

  const [statusLabel, statusTone] = statusLabels[conversation.status];

  return (
    <div className="workspace-page workspace-page--conversation">
      <Link className="back-link" to="/app/conversas">
        <ArrowLeft size={16} /> Voltar para conversas
      </Link>
      <header className="conversation-header">
        <div className="conversation-header__identity">
          <span className="conversation-avatar">
            <UserRound />
          </span>
          <div>
            <p className="eyebrow">Atendimento real</p>
            <h1>{customer?.display_name || "Cliente sem nome"}</h1>
            <span>
              <Instagram size={15} /> {conversation.channel_name_snapshot}
              <Bot size={15} /> {conversation.agent_name_snapshot}
            </span>
          </div>
        </div>
        <div className="conversation-header__state">
          <StatusBadge tone={statusTone}>{statusLabel}</StatusBadge>
          <button
            className="icon-button"
            type="button"
            title="Atualizar conversa"
            onClick={() => void load()}
          >
            <RefreshCw size={18} />
          </button>
        </div>
      </header>

      {error && <Alert>{error}</Alert>}
      {success && <Alert tone="success">{success}</Alert>}
      {conversation.status === "waiting_human" && (
        <Alert>
          Esta conversa aguarda atendimento humano
          {conversation.handoff_reason ? `: ${conversation.handoff_reason}` : "."}
        </Alert>
      )}

      <section className="conversation-actions panel">
        <div>
          <strong>Controle do atendimento</strong>
          <p>
            Responsável:{" "}
            {conversation.assigned_user_name_snapshot || "nenhum atendente humano"}
          </p>
        </div>
        <div>
          {conversation.status === "open" && (
            <button
              className="button button--secondary"
              type="button"
              onClick={() => setHandoffOpen((open) => !open)}
            >
              <ShieldAlert size={17} /> Solicitar humano
            </button>
          )}
          {conversation.status !== "closed" &&
            conversation.status !== "human_active" && (
              <button
                className="button button--primary"
                disabled={Boolean(working)}
                type="button"
                onClick={() =>
                  void runAction("claim", "Você assumiu esta conversa.")
                }
              >
                <UserCheck size={17} /> Assumir
              </button>
            )}
          {canRelease && (
            <button
              className="button button--secondary"
              disabled={Boolean(working)}
              type="button"
              onClick={() =>
                void runAction(
                  "release",
                  "Conversa devolvida para a fila de atendimento humano.",
                )
              }
            >
              <UserRoundX size={17} /> Liberar
            </button>
          )}
          {canResumeAi && (
            <button
              className="button button--primary"
              disabled={Boolean(working)}
              type="button"
              onClick={() =>
                void runAction(
                  "resumeAi",
                  "Atendimento devolvido à IA. A próxima mensagem será processada pelo agente.",
                )
              }
            >
              <Bot size={17} /> Devolver para a IA
            </button>
          )}
          {canClose && (
            <button
              className="button button--secondary"
              disabled={Boolean(working)}
              type="button"
              onClick={() => setConfirmAction("close")}
            >
              <XCircle size={17} /> Encerrar
            </button>
          )}
          {isOwner && conversation.status === "closed" && (
            <button
              className="button button--primary"
              disabled={Boolean(working)}
              type="button"
              onClick={() => setConfirmAction("reopen")}
            >
              <RotateCcw size={17} /> Reabrir
            </button>
          )}
          {isOwner && (
            <button
              className="button button--secondary"
              disabled={Boolean(working)}
              type="button"
              onClick={() => setConfirmAction("reset")}
            >
              <LockKeyhole size={17} /> Resetar memória
            </button>
          )}
        </div>
      </section>

      {handoffOpen && (
        <form className="handoff-form panel" onSubmit={requestHandoff}>
          <label htmlFor="handoff-reason">Por que esta conversa precisa de uma pessoa?</label>
          <textarea
            id="handoff-reason"
            maxLength={2000}
            rows={3}
            value={handoffReason}
            placeholder="Ex.: cliente pediu para negociar uma condição não cadastrada."
            onChange={(event) => setHandoffReason(event.target.value)}
          />
          <div>
            <button
              className="button button--secondary"
              type="button"
              onClick={() => setHandoffOpen(false)}
            >
              Cancelar
            </button>
            <button
              className="button button--primary"
              disabled={!handoffReason.trim() || Boolean(working)}
            >
              {working === "handoff" ? (
                <LoaderCircle className="spin" size={17} />
              ) : (
                <ShieldAlert size={17} />
              )}
              Confirmar handoff
            </button>
          </div>
        </form>
      )}

      <section className="conversation-timeline panel">
        <div className="section-heading">
          <div>
            <h2>Histórico</h2>
            <p>Últimas {messages.length} mensagens, em ordem cronológica.</p>
          </div>
          {conversation.memory_reset_at && (
            <span className="memory-reset">
              <RotateCcw size={14} /> Memória resetada em{" "}
              {formatDate(conversation.memory_reset_at)}
            </span>
          )}
        </div>
        {groupedMessages.length === 0 ? (
          <EmptyPanel
            icon={<MessageCircle />}
            title="Nenhuma mensagem"
            description="O histórico desta conversa ainda está vazio."
          />
        ) : (
          <div className="conversation-messages">
            {groupedMessages.map((message) => {
              const fromCustomer = message.sender_type === "customer";
              const fromAgent = message.sender_type === "agent";
              return (
                <article
                  className={`conversation-message conversation-message--${
                    fromCustomer ? "customer" : "outbound"
                  }`}
                  key={message.id}
                >
                  <span>
                    {fromCustomer ? (
                      <CircleUserRound />
                    ) : fromAgent ? (
                      <Bot />
                    ) : (
                      <UserRound />
                    )}
                  </span>
                  <div>
                    <header>
                      <strong>
                        {fromCustomer
                          ? customer?.display_name || "Cliente"
                          : fromAgent
                            ? conversation.agent_name_snapshot
                            : message.author_name_snapshot || "Sistema"}
                      </strong>
                      <time dateTime={message.occurred_at}>
                        {formatDate(message.occurred_at)}
                      </time>
                    </header>
                    <p>{message.content}</p>
                    <footer>
                      <span
                        className={
                          message.delivery_status === "failed"
                            ? "delivery delivery--failed"
                            : "delivery"
                        }
                      >
                        {message.delivery_status === "failed" ? (
                          <XCircle size={13} />
                        ) : message.delivery_status === "read" ? (
                          <CheckCircle2 size={13} />
                        ) : (
                          <Clock3 size={13} />
                        )}
                        {deliveryLabels[message.delivery_status]}
                      </span>
                      {message.needs_human && (
                        <span className="message-needs-human">
                          <ShieldAlert size={13} /> Requer humano
                        </span>
                      )}
                    </footer>
                    {message.warning_codes.length > 0 && (
                      <div className="message-warnings">
                        {message.warning_codes.map((warning) => (
                          <span key={warning}>
                            <ShieldAlert size={13} />
                            {warningLabels[warning] ?? warning}
                          </span>
                        ))}
                      </div>
                    )}
                    {message.ai_sources && message.ai_sources.length > 0 && (
                      <details className="message-sources">
                        <summary>
                          <BookOpen size={14} /> {message.ai_sources.length} fonte
                          {message.ai_sources.length === 1 ? "" : "s"}
                        </summary>
                        <div>
                          {message.ai_sources.map((source, index) => (
                            <article key={`${sourceText(source, "source_id")}-${index}`}>
                              <strong>
                                {sourceText(source, "title") || "Fonte de conhecimento"}
                              </strong>
                              <small>
                                {sourceText(source, "knowledge_base_name") ||
                                  sourceText(source, "kind")}
                              </small>
                              {sourceText(source, "excerpt") && (
                                <p>{sourceText(source, "excerpt")}</p>
                              )}
                            </article>
                          ))}
                        </div>
                      </details>
                    )}
                  </div>
                </article>
              );
            })}
            <div ref={messagesEndRef} />
          </div>
        )}
      </section>

      {canReply ? (
        <form className="human-reply-composer panel" onSubmit={sendReply}>
          <label htmlFor="human-reply">Resposta humana</label>
          <div>
            <textarea
              id="human-reply"
              maxLength={10000}
              rows={3}
              value={reply}
              placeholder="Digite uma resposta para o cliente…"
              disabled={working === "reply"}
              onChange={(event) => {
                setReply(event.target.value);
                if (replyRequestId) setReplyRequestId("");
              }}
              onKeyDown={(event) => {
                if (event.key === "Enter" && !event.shiftKey) {
                  event.preventDefault();
                  event.currentTarget.form?.requestSubmit();
                }
              }}
            />
            <button
              className="button button--primary"
              disabled={!reply.trim() || Boolean(working)}
            >
              {working === "reply" ? (
                <LoaderCircle className="spin" size={17} />
              ) : (
                <Send size={17} />
              )}
              Enfileirar resposta
            </button>
          </div>
          <small>
            Enter envia · Shift + Enter quebra a linha. A entrega respeita as
            travas do outbox e pode aguardar autorização do Owner.
          </small>
        </form>
      ) : (
        <section className="human-reply-locked panel">
          <LockKeyhole />
          <div>
            <strong>Resposta humana indisponível neste estado</strong>
            <p>
              {conversation.status === "closed"
                ? "Reabra e assuma a conversa antes de responder."
                : conversation.status === "human_active"
                  ? `O atendimento está com ${
                      conversation.assigned_user_name_snapshot || "outra pessoa"
                    }.`
                  : "Assuma a conversa para habilitar o envio com sua autoria."}
            </p>
          </div>
        </section>
      )}

      <ConfirmDialog
        open={confirmAction !== null}
        title={
          confirmAction === "close"
            ? "Encerrar conversa?"
            : confirmAction === "reopen"
              ? "Reabrir conversa?"
              : "Resetar memória da IA?"
        }
        description={
          confirmAction === "close"
            ? "A conversa será marcada como encerrada. Uma nova mensagem externa poderá reabri-la."
            : confirmAction === "reopen"
              ? "A conversa voltará para a automação, sem atendente atribuído."
              : "Mensagens anteriores ao reset deixarão de compor o contexto futuro da IA. O histórico continuará visível."
        }
        confirmLabel={
          confirmAction === "close"
            ? "Encerrar"
            : confirmAction === "reopen"
              ? "Reabrir"
              : "Resetar memória"
        }
        busy={Boolean(working)}
        onCancel={() => setConfirmAction(null)}
        onConfirm={() => {
          if (confirmAction === "close")
            void runAction("close", "Conversa encerrada.");
          if (confirmAction === "reopen")
            void runAction("reopen", "Conversa reaberta para a automação.");
          if (confirmAction === "reset")
            void runAction(
              "resetMemory",
              "Memória da IA resetada; o histórico foi preservado.",
            );
        }}
      />
    </div>
  );
}

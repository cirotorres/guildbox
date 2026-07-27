import {
  ArrowLeft,
  CircleCheck,
  Instagram,
  Link2,
  Link2Off,
  Power,
  RefreshCw,
  Save,
  Trash2,
  Unplug,
} from "lucide-react";
import { useEffect, useState, type FormEvent } from "react";
import { Link, useLocation, useNavigate, useParams } from "react-router-dom";

import { ApiError } from "../api/client";
import { channelsApi } from "../api/channels";
import type { Channel } from "../api/types";
import { useAuth } from "../auth/AuthContext";
import { ConfirmDialog } from "../components/ConfirmDialog";
import { Alert } from "../components/Feedback";
import { FormField } from "../components/FormField";
import { PageHeader, PageSkeleton, StatusBadge } from "../components/PageElements";

export function ChannelDetailPage() {
  const { channelId = "" } = useParams();
  const { user } = useAuth();
  const navigate = useNavigate();
  const location = useLocation();
  const [channel, setChannel] = useState<Channel | null>(null);
  const [name, setName] = useState("");
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [toggling, setToggling] = useState(false);
  const [connecting, setConnecting] = useState(false);
  const [checkingHealth, setCheckingHealth] = useState(false);
  const [disconnecting, setDisconnecting] = useState(false);
  const [deleting, setDeleting] = useState(false);
  const [confirmDisconnect, setConfirmDisconnect] = useState(false);
  const [confirmDelete, setConfirmDelete] = useState(false);
  const [error, setError] = useState("");
  const [success, setSuccess] = useState(
    (location.state as { success?: string } | null)?.success ?? "",
  );
  const isOwner = user?.role === "owner";

  useEffect(() => {
    channelsApi
      .get(channelId)
      .then((result) => {
        setChannel(result);
        setName(result.name);
      })
      .catch((caught) =>
        setError(caught instanceof ApiError ? caught.message : "Falha ao carregar canal."),
      )
      .finally(() => setLoading(false));
  }, [channelId]);

  useEffect(() => {
    if (channel?.connection_status !== "pending") return;
    const timer = window.setInterval(() => {
      channelsApi
        .get(channelId)
        .then((result) => {
          setChannel(result);
          if (result.connection_status === "connected") {
            setSuccess("Conta Instagram conectada com sucesso.");
          }
        })
        .catch(() => undefined);
    }, 3_000);
    return () => window.clearInterval(timer);
  }, [channel?.connection_status, channelId]);

  async function save(event: FormEvent) {
    event.preventDefault();
    setSaving(true);
    setError("");
    setSuccess("");
    try {
      const updated = await channelsApi.update(channelId, { name: name.trim() });
      setChannel(updated);
      setName(updated.name);
      setSuccess("Nome do canal atualizado.");
    } catch (caught) {
      setError(caught instanceof ApiError ? caught.message : "Falha ao atualizar canal.");
    } finally {
      setSaving(false);
    }
  }

  async function toggle() {
    if (!channel) return;
    setToggling(true);
    setError("");
    setSuccess("");
    try {
      const updated = await channelsApi.update(channelId, {
        is_active: !channel.is_active,
      });
      setChannel(updated);
      setSuccess(
        updated.is_active
          ? "Registro do canal habilitado no sistema."
          : "Registro do canal desabilitado no sistema.",
      );
    } catch (caught) {
      setError(caught instanceof ApiError ? caught.message : "Falha ao alterar status.");
    } finally {
      setToggling(false);
    }
  }

  async function connect() {
    setConnecting(true);
    setError("");
    setSuccess("");
    try {
      const result = await channelsApi.startConnection(channelId);
      window.location.assign(result.authorization_url);
    } catch (caught) {
      setError(
        caught instanceof ApiError
          ? caught.message
          : "Falha ao iniciar conexão com o Instagram.",
      );
      setConnecting(false);
    }
  }

  async function refreshHealth() {
    setCheckingHealth(true);
    setError("");
    setSuccess("");
    try {
      await channelsApi.refreshHealth(channelId);
      const updated = await channelsApi.get(channelId);
      setChannel(updated);
      setSuccess("Saúde da conexão atualizada.");
    } catch (caught) {
      setError(
        caught instanceof ApiError
          ? caught.message
          : "Falha ao consultar a saúde da conexão.",
      );
    } finally {
      setCheckingHealth(false);
    }
  }

  async function disconnect() {
    setDisconnecting(true);
    setError("");
    setSuccess("");
    try {
      const updated = await channelsApi.disconnect(channelId);
      setChannel(updated);
      setSuccess("Conta externa desconectada. O histórico foi preservado.");
      setConfirmDisconnect(false);
    } catch (caught) {
      setError(
        caught instanceof ApiError
          ? caught.message
          : "Falha ao desconectar a conta externa.",
      );
    } finally {
      setDisconnecting(false);
    }
  }

  async function remove() {
    setDeleting(true);
    setError("");
    try {
      await channelsApi.remove(channelId);
      navigate("/app/canais", {
        replace: true,
        state: { success: "Canal removido." },
      });
    } catch (caught) {
      setError(caught instanceof ApiError ? caught.message : "Falha ao remover canal.");
      setDeleting(false);
      setConfirmDelete(false);
    }
  }

  return (
    <div className="workspace-page workspace-page--narrow">
      <Link className="back-link" to="/app/canais">
        <ArrowLeft size={16} />
        Voltar para canais
      </Link>
      {loading && <PageSkeleton rows={4} />}
      {error && <Alert>{error}</Alert>}
      {success && <Alert tone="success">{success}</Alert>}
      {channel && (
        <>
          <PageHeader
            eyebrow="Canal Instagram"
            title={channel.name}
            description="Configuração do registro interno e situação do vínculo externo."
            actions={
              <StatusBadge tone={channel.is_active ? "success" : "neutral"}>
                {channel.is_active ? "Habilitado" : "Desabilitado"}
              </StatusBadge>
            }
          />
          <section className="panel channel-overview">
            <span className="platform-icon platform-icon--large">
              <Instagram />
            </span>
            <div>
              <small>Tipo</small>
              <strong>Instagram</strong>
            </div>
            <div>
              <small>Vínculo externo</small>
              <strong>
                {channel.is_linked ? <Link2 size={17} /> : <Link2Off size={17} />}
                {channel.is_linked ? "Vinculado" : "Não vinculado"}
              </strong>
              {channel.external_username && <small>@{channel.external_username}</small>}
            </div>
            <div>
              <small>Saúde</small>
              <strong>
                {channel.health_status === "healthy" && <CircleCheck size={17} />}
                {connectionHealthLabel(channel)}
              </strong>
            </div>
          </section>

          {channel.connection_status === "pending" && (
            <Alert tone="info">
              Aguardando a confirmação da Zernio. Esta tela verifica o vínculo
              automaticamente; conclua a autorização na janela externa.
            </Alert>
          )}

          <section className="panel operational-setting">
            <div>
              <span className="section-icon">
                {channel.is_linked ? <Link2 /> : <Link2Off />}
              </span>
              <div>
                <h2>Conexão Instagram</h2>
                <p>{connectionDescription(channel)}</p>
              </div>
            </div>
            {isOwner ? (
              <div className="channel-actions">
                {channel.is_linked && (
                  <button
                    className="button button--secondary"
                    disabled={checkingHealth}
                    type="button"
                    onClick={() => void refreshHealth()}
                  >
                    <RefreshCw size={17} />
                    {checkingHealth ? "Consultando…" : "Verificar saúde"}
                  </button>
                )}
                {channel.connection_status !== "connected" && (
                  <button
                    className="button button--primary"
                    disabled={connecting}
                    type="button"
                    onClick={() => void connect()}
                  >
                    <Instagram size={17} />
                    {connecting
                      ? "Preparando…"
                      : channel.connection_status === "needs_reconnect"
                        ? "Reconectar Instagram"
                        : "Conectar Instagram"}
                  </button>
                )}
                {channel.is_linked && (
                  <button
                    className="button button--danger"
                    type="button"
                    onClick={() => setConfirmDisconnect(true)}
                  >
                    <Unplug size={17} />
                    Desconectar
                  </button>
                )}
              </div>
            ) : (
              <p className="form-note">
                Somente o proprietário pode gerenciar a conexão.
              </p>
            )}
          </section>

          <section className="panel settings-card">
            <div className="section-heading">
              <div>
                <h2>Identificação</h2>
                <p>Nome usado internamente pela equipe.</p>
              </div>
            </div>
            <form onSubmit={save}>
              <FormField
                label="Nome do canal"
                name="channel_name"
                maxLength={255}
                value={name}
                disabled={!isOwner}
                onChange={(event) => setName(event.target.value)}
                required
              />
              {isOwner && (
                <button
                  className="button button--primary button--fit"
                  disabled={saving || name.trim() === channel.name}
                >
                  <Save size={17} />
                  {saving ? "Salvando…" : "Salvar nome"}
                </button>
              )}
            </form>
          </section>

          <section className="panel operational-setting">
            <div>
              <span className="section-icon">
                <Power />
              </span>
              <div>
                <h2>Registro no sistema</h2>
                <p>
                  Habilitar permite que o backend considere este canal ativo. Isso
                  não conecta, reconecta ou altera a conta na Zernio.
                </p>
              </div>
            </div>
            {isOwner ? (
              <button
                className={`button ${
                  channel.is_active ? "button--secondary" : "button--primary"
                }`}
                disabled={toggling}
                type="button"
                onClick={() => void toggle()}
              >
                {toggling
                  ? "Atualizando…"
                  : channel.is_active
                    ? "Desabilitar registro"
                    : "Habilitar registro"}
              </button>
            ) : (
              <p className="form-note">Somente o proprietário pode alterar o status.</p>
            )}
          </section>

          {isOwner && (
            <section className="danger-zone">
              <div>
                <h2>Remover canal</h2>
                <p>
                  Esta ação é permanente e pode remover dados dependentes do canal.
                </p>
              </div>
              <button
                className="button button--danger"
                type="button"
                onClick={() => setConfirmDelete(true)}
              >
                <Trash2 size={17} />
                Remover canal
              </button>
            </section>
          )}
        </>
      )}

      <ConfirmDialog
        open={confirmDisconnect}
        title="Desconectar esta conta?"
        description="A Zernio perderá o vínculo com o Instagram. O canal será desabilitado, mas conversas e mensagens já registradas serão preservadas."
        confirmLabel="Desconectar conta"
        busy={disconnecting}
        onCancel={() => !disconnecting && setConfirmDisconnect(false)}
        onConfirm={() => void disconnect()}
      />

      <ConfirmDialog
        open={confirmDelete}
        title="Remover este canal?"
        description="O registro e seus dados dependentes poderão ser removidos permanentemente. Esta ação não desconecta a conta na Zernio."
        confirmLabel="Remover canal"
        busy={deleting}
        onCancel={() => !deleting && setConfirmDelete(false)}
        onConfirm={() => void remove()}
      />
    </div>
  );
}

function connectionHealthLabel(channel: Channel): string {
  if (channel.connection_status === "needs_reconnect") return "Reconexão necessária";
  if (channel.connection_status === "pending") return "Conexão pendente";
  if (channel.connection_status === "not_connected") return "Não verificada";
  if (channel.connection_status === "disconnected") return "Desconectada";
  const labels = {
    unknown: "Ainda não verificada",
    healthy: "Saudável",
    warning: "Atenção",
    error: "Com problema",
  };
  return labels[channel.health_status];
}

function connectionDescription(channel: Channel): string {
  if (channel.connection_status === "needs_reconnect") {
    return "A autorização expirou ou foi revogada. Reconecte para voltar a atender.";
  }
  if (channel.connection_status === "pending") {
    return "Uma autorização está em andamento e será confirmada pelo webhook.";
  }
  if (channel.connection_status === "connected") {
    return "A conta está vinculada. A verificação consulta token e permissões na Zernio.";
  }
  return "Autorize a conta Instagram Business sem compartilhar credenciais com o GuildBox.";
}

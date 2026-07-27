import { ArrowRight, Instagram, Plus, RadioTower } from "lucide-react";
import { useCallback, useEffect, useState } from "react";
import { Link, useLocation } from "react-router-dom";

import { ApiError } from "../api/client";
import { channelsApi } from "../api/channels";
import type { Channel } from "../api/types";
import { useAuth } from "../auth/AuthContext";
import { Alert } from "../components/Feedback";
import {
  EmptyPanel,
  PageHeader,
  PageSkeleton,
  StatusBadge,
} from "../components/PageElements";

export function ChannelsPage() {
  const { user } = useAuth();
  const location = useLocation();
  const [channels, setChannels] = useState<Channel[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const success = (location.state as { success?: string } | null)?.success;
  const isOwner = user?.role === "owner";

  const load = useCallback(async () => {
    setLoading(true);
    setError("");
    try {
      setChannels(await channelsApi.list());
    } catch (caught) {
      setError(caught instanceof ApiError ? caught.message : "Falha ao carregar canais.");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  return (
    <div className="workspace-page">
      <PageHeader
        eyebrow="Canais"
        title="Canais de atendimento"
        description="Gerencie os registros internos usados para organizar seus atendimentos."
        actions={
          isOwner ? (
            <Link className="button button--primary" to="/app/canais/novo">
              <Plus size={18} />
              Novo canal
            </Link>
          ) : undefined
        }
      />
      <Alert tone="info">
        Cadastrar um canal aqui não conecta uma conta ao Instagram. A vinculação
        externa continua administrada separadamente enquanto o Connect flow da
        Zernio não está disponível.
      </Alert>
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
      ) : channels.length === 0 ? (
        <section className="panel">
          <EmptyPanel
            icon={<RadioTower />}
            title="Nenhum canal cadastrado"
            description={
              isOwner
                ? "Crie um registro lógico para começar a organizar o Instagram."
                : "O proprietário ainda não cadastrou canais para esta empresa."
            }
            action={
              isOwner ? (
                <Link className="button button--primary" to="/app/canais/novo">
                  Cadastrar Instagram
                </Link>
              ) : undefined
            }
          />
        </section>
      ) : (
        <section className="channel-list-grid">
          {channels.map((channel) => (
            <article className="management-card" key={channel.id}>
              <div className="management-card__top">
                <span className="platform-icon platform-icon--large">
                  <Instagram />
                </span>
                <div>
                  <small>Instagram</small>
                  <h2>{channel.name}</h2>
                </div>
                <StatusBadge tone={channel.is_active ? "success" : "neutral"}>
                  {channel.is_active ? "Habilitado" : "Desabilitado"}
                </StatusBadge>
              </div>
              <div className="connection-state">
                <span
                  className={`connection-dot${
                    channel.is_linked ? " connection-dot--linked" : ""
                  }`}
                />
                <div>
                  <strong>
                    {channel.is_linked
                      ? "Conta externa vinculada"
                      : "Sem conta externa vinculada"}
                  </strong>
                  <p>
                    {channel.is_linked
                      ? "O backend possui o vínculo externo deste canal."
                      : "Este é apenas um registro interno por enquanto."}
                  </p>
                </div>
              </div>
              <Link className="management-card__link" to={`/app/canais/${channel.id}`}>
                {isOwner ? "Gerenciar canal" : "Ver canal"}
                <ArrowRight size={17} />
              </Link>
            </article>
          ))}
        </section>
      )}
    </div>
  );
}

import { Plus } from "lucide-react";
import { useCallback, useEffect, useState } from "react";
import { Link, useLocation } from "react-router-dom";

import { ApiError } from "../api/client";
import { channelsApi } from "../api/channels";
import type { Channel } from "../api/types";
import { useAuth } from "../auth/AuthContext";
import { Alert } from "../components/Feedback";
import { PageHeader, PageSkeleton } from "../components/PageElements";
import instagramIcon from "../assets/icons/icon-insta.png";
import telegramIcon from "../assets/icons/icon-telegram.png";
import whatsappIcon from "../assets/icons/icon-whatsapp.png";

interface PlatformCardSpec {
  key: string;
  name: string;
  status: string;
  description: string;
  icon: "instagram" | "whatsapp" | "telegram";
  href?: string;
  buttonLabel: string;
  connected?: boolean;
  disabled?: boolean;
  username?: string | null;
}

function platformDescription(channel: Channel) {
  if (channel.connection_status === "needs_reconnect") {
    return "A conta precisa ser reconectada para manter o atendimento funcionando.";
  }
  if (channel.is_linked) {
    return "Conta do Instagram conectada para receber e responder mensagens.";
  }
  return "Conecte sua conta do Instagram para começar a receber e responder mensagens.";
}

function platformStatus(channel: Channel) {
  if (channel.connection_status === "needs_reconnect") return "Reconectar";
  if (channel.is_linked && channel.is_active) return "Conectado";
  if (channel.is_linked) return "Pausado";
  return "Não conectado";
}

function PlatformIcon({ type }: { type: PlatformCardSpec["icon"] }) {
  if (type === "instagram") {
    return <img src={instagramIcon} alt="" aria-hidden="true" />;
  }
  if (type === "whatsapp") {
    return <img src={whatsappIcon} alt="" aria-hidden="true" />;
  }
  return <img src={telegramIcon} alt="" aria-hidden="true" />;
}

function ChannelPlatformCard({ spec }: { spec: PlatformCardSpec }) {
  const content = (
    <>
      <div className="channel-platform-card__header">
        <span className={`channel-platform-icon channel-platform-icon--${spec.icon}`}>
          <PlatformIcon type={spec.icon} />
        </span>
        <div>
          <h2>{spec.name}</h2>
          <span
            className={`channel-platform-status${
              spec.connected ? " channel-platform-status--connected" : ""
            }`}
          >
            {spec.status}
          </span>
          {spec.username && <small>@{spec.username.replace(/^@/, "")}</small>}
        </div>
      </div>
      <p>{spec.description}</p>
      <span className="channel-platform-card__button">{spec.buttonLabel}</span>
    </>
  );

  if (spec.href && !spec.disabled) {
    return (
      <Link
        className={`channel-platform-card${
          spec.connected ? " channel-platform-card--connected" : ""
        }`}
        to={spec.href}
      >
        {content}
      </Link>
    );
  }

  return (
    <article
      className={`channel-platform-card channel-platform-card--disabled${
        spec.connected ? " channel-platform-card--connected" : ""
      }`}
    >
      {content}
    </article>
  );
}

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

  const instagramCards: PlatformCardSpec[] =
    channels.length > 0
      ? channels.map((channel) => ({
          key: channel.id,
          name: channel.name || "Instagram",
          status: platformStatus(channel),
          description: platformDescription(channel),
          icon: "instagram",
          href: `/app/canais/${channel.id}`,
          buttonLabel: channel.is_linked ? "Gerenciar" : "Conectar",
          connected: channel.is_linked && channel.is_active,
          username: channel.external_username,
        }))
      : [
          {
            key: "instagram-placeholder",
            name: "Instagram",
            status: "Não conectado",
            description:
              "Conecte sua conta do Instagram para começar a receber e responder mensagens.",
            icon: "instagram",
            href: isOwner ? "/app/canais/novo" : undefined,
            buttonLabel: isOwner ? "Conectar" : "Aguardando proprietário",
          },
        ];

  const platformCards: PlatformCardSpec[] = [
    ...instagramCards,
    {
      key: "whatsapp-placeholder",
      name: "WhatsApp",
      status: "Não conectado",
      description:
        "Conecte sua conta do WhatsApp para gerenciar conversas e automatizar atendimentos.",
      icon: "whatsapp",
      buttonLabel: "Em breve",
      disabled: true,
    },
    {
      key: "telegram-placeholder",
      name: "Telegram",
      status: "Não conectado",
      description:
        "Conecte seu Telegram para receber mensagens e organizar atendimentos.",
      icon: "telegram",
      buttonLabel: "Em breve",
      disabled: true,
    },
  ];

  return (
    <div className="workspace-page">
      <PageHeader
        eyebrow="Canais"
        title="Canais de atendimento"
        description="Gerencie os canais conectados e organize seus atendimentos."
        actions={
          isOwner ? (
            <Link className="button button--primary" to="/app/canais/novo">
              <Plus size={18} />
              Novo canal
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
      ) : (
        <section className="channel-platform-grid" aria-label="Canais disponíveis">
          {platformCards.map((spec) => (
            <ChannelPlatformCard key={spec.key} spec={spec} />
          ))}
          {isOwner && (
            <Link className="channel-platform-add-card" to="/app/canais/novo">
              <span>
                <Plus size={34} />
              </span>
              <strong>Conectar novo canal</strong>
              <small>Instagram, WhatsApp, Telegram e mais.</small>
            </Link>
          )}
        </section>
      )}
    </div>
  );
}

import { MailPlus, Trash2, UserRound, Users } from "lucide-react";
import { useCallback, useEffect, useState, type FormEvent } from "react";

import { ApiError } from "../api/client";
import { companiesApi } from "../api/companies";
import type { Invitation, User } from "../api/types";
import { useAuth } from "../auth/AuthContext";
import { ConfirmDialog } from "../components/ConfirmDialog";
import { Alert } from "../components/Feedback";
import { FormField } from "../components/FormField";
import {
  EmptyPanel,
  PageHeader,
  PageSkeleton,
  StatusBadge,
} from "../components/PageElements";

type Removal =
  | { kind: "user"; id: string; label: string }
  | { kind: "invitation"; id: string; label: string }
  | null;

function formatDate(value: string) {
  return new Intl.DateTimeFormat("pt-BR", {
    day: "2-digit",
    month: "short",
    year: "numeric",
  }).format(new Date(value));
}

export function TeamPage() {
  const { user: currentUser } = useAuth();
  const [users, setUsers] = useState<User[]>([]);
  const [invitations, setInvitations] = useState<Invitation[]>([]);
  const [email, setEmail] = useState("");
  const [loading, setLoading] = useState(true);
  const [inviting, setInviting] = useState(false);
  const [removing, setRemoving] = useState(false);
  const [removal, setRemoval] = useState<Removal>(null);
  const [error, setError] = useState("");
  const [success, setSuccess] = useState("");

  const load = useCallback(async () => {
    setLoading(true);
    setError("");
    try {
      const [members, pendingInvitations] = await Promise.all([
        companiesApi.listUsers(),
        companiesApi.listInvitations(),
      ]);
      setUsers(members);
      setInvitations(pendingInvitations);
    } catch (caught) {
      setError(caught instanceof ApiError ? caught.message : "Falha ao carregar equipe.");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  async function invite(event: FormEvent) {
    event.preventDefault();
    setError("");
    setSuccess("");
    setInviting(true);
    try {
      const invitation = await companiesApi.invite(email);
      setInvitations((current) => [invitation, ...current]);
      setEmail("");
      setSuccess(
        "Convite criado. Sem Resend configurado, consulte o link no log do backend.",
      );
    } catch (caught) {
      setError(caught instanceof ApiError ? caught.message : "Falha ao criar convite.");
    } finally {
      setInviting(false);
    }
  }

  async function confirmRemoval() {
    if (!removal) return;
    setRemoving(true);
    setError("");
    setSuccess("");
    try {
      if (removal.kind === "user") {
        await companiesApi.removeUser(removal.id);
        setUsers((current) => current.filter((item) => item.id !== removal.id));
        setSuccess("Operador removido da empresa.");
      } else {
        await companiesApi.revokeInvitation(removal.id);
        setInvitations((current) => current.filter((item) => item.id !== removal.id));
        setSuccess("Convite revogado.");
      }
      setRemoval(null);
    } catch (caught) {
      setError(caught instanceof ApiError ? caught.message : "Não foi possível remover.");
    } finally {
      setRemoving(false);
    }
  }

  return (
    <div className="workspace-page">
      <PageHeader
        eyebrow="Equipe"
        title="Pessoas e convites"
        description="Gerencie quem pode acessar a empresa. Novos membros entram como Operadores."
      />
      {error && <Alert>{error}</Alert>}
      {success && <Alert tone="success">{success}</Alert>}

      <section className="panel invite-panel">
        <div>
          <span className="section-icon">
            <MailPlus />
          </span>
          <div>
            <h2>Convidar operador</h2>
            <p>O convite expira conforme a configuração do backend.</p>
          </div>
        </div>
        <form onSubmit={invite}>
          <FormField
            aria-label="E-mail do novo operador"
            label="E-mail"
            name="invitation_email"
            type="email"
            autoComplete="email"
            placeholder="pessoa@empresa.com"
            value={email}
            onChange={(event) => setEmail(event.target.value)}
            required
          />
          <button className="button button--primary" disabled={inviting}>
            {inviting ? "Enviando…" : "Enviar convite"}
          </button>
        </form>
      </section>

      {loading ? (
        <PageSkeleton rows={5} />
      ) : (
        <>
          <section className="panel table-panel">
            <div className="section-heading">
              <div>
                <h2>Membros</h2>
                <p>{users.length} acesso{users.length === 1 ? "" : "s"} cadastrado{users.length === 1 ? "" : "s"}.</p>
              </div>
            </div>
            {users.length === 0 ? (
              <EmptyPanel
                icon={<Users />}
                title="Nenhum membro encontrado"
                description="A empresa ainda não possui usuários visíveis."
              />
            ) : (
              <div className="data-list">
                {users.map((member) => (
                  <article className="data-row" key={member.id}>
                    <span className="data-avatar">
                      <UserRound />
                    </span>
                    <div className="data-main">
                      <strong>
                        {member.name}
                        {member.id === currentUser?.id && <small>Você</small>}
                      </strong>
                      <span>{member.email}</span>
                    </div>
                    <StatusBadge tone={member.role === "owner" ? "success" : "neutral"}>
                      {member.role === "owner" ? "Proprietário" : "Operador"}
                    </StatusBadge>
                    <span className="data-date">Desde {formatDate(member.created_at)}</span>
                    {member.role === "operator" ? (
                      <button
                        aria-label={`Remover ${member.name}`}
                        className="row-action row-action--danger"
                        title="Remover operador"
                        type="button"
                        onClick={() =>
                          setRemoval({ kind: "user", id: member.id, label: member.name })
                        }
                      >
                        <Trash2 size={17} />
                      </button>
                    ) : (
                      <span className="row-action-placeholder" />
                    )}
                  </article>
                ))}
              </div>
            )}
          </section>

          <section className="panel table-panel">
            <div className="section-heading">
              <div>
                <h2>Convites pendentes</h2>
                <p>Apenas convites ainda válidos e não aceitos aparecem aqui.</p>
              </div>
            </div>
            {invitations.length === 0 ? (
              <EmptyPanel
                icon={<MailPlus />}
                title="Nenhum convite pendente"
                description="Use o formulário acima quando quiser adicionar um Operador."
              />
            ) : (
              <div className="data-list">
                {invitations.map((invitation) => (
                  <article className="data-row data-row--invitation" key={invitation.id}>
                    <span className="data-avatar data-avatar--mail">
                      <MailPlus />
                    </span>
                    <div className="data-main">
                      <strong>{invitation.email}</strong>
                      <span>Criado em {formatDate(invitation.created_at)}</span>
                    </div>
                    <StatusBadge tone="warning">Pendente</StatusBadge>
                    <span className="data-date">
                      Expira em {formatDate(invitation.expires_at)}
                    </span>
                    <button
                      aria-label={`Revogar convite de ${invitation.email}`}
                      className="row-action row-action--danger"
                      title="Revogar convite"
                      type="button"
                      onClick={() =>
                        setRemoval({
                          kind: "invitation",
                          id: invitation.id,
                          label: invitation.email,
                        })
                      }
                    >
                      <Trash2 size={17} />
                    </button>
                  </article>
                ))}
              </div>
            )}
          </section>
        </>
      )}

      <ConfirmDialog
        open={Boolean(removal)}
        title={removal?.kind === "user" ? "Remover operador?" : "Revogar convite?"}
        description={
          removal?.kind === "user"
            ? `${removal.label} perderá o acesso à empresa.`
            : `O convite enviado para ${removal?.label ?? ""} não poderá mais ser utilizado.`
        }
        confirmLabel={removal?.kind === "user" ? "Remover operador" : "Revogar convite"}
        busy={removing}
        onCancel={() => !removing && setRemoval(null)}
        onConfirm={() => void confirmRemoval()}
      />
    </div>
  );
}

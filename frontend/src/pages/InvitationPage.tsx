import { useEffect, useState, type FormEvent } from "react";
import { Link, useNavigate, useSearchParams } from "react-router-dom";

import { authApi } from "../api/auth";
import { ApiError } from "../api/client";
import type { InvitationInfo } from "../api/types";
import { useAuth } from "../auth/AuthContext";
import { Alert, InlineLoader } from "../components/Feedback";
import { FormField } from "../components/FormField";

export function InvitationPage() {
  const [params] = useSearchParams();
  const token = params.get("token") ?? "";
  const navigate = useNavigate();
  const { acceptInvitation } = useAuth();
  const [invitation, setInvitation] = useState<InvitationInfo | null>(null);
  const [loading, setLoading] = useState(Boolean(token));
  const [name, setName] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState(token ? "" : "Token de convite não encontrado.");
  const [submitting, setSubmitting] = useState(false);

  useEffect(() => {
    if (!token) return;
    authApi
      .invitation(token)
      .then(setInvitation)
      .catch((caught) =>
        setError(caught instanceof ApiError ? caught.message : "Convite inválido."),
      )
      .finally(() => setLoading(false));
  }, [token]);

  async function submit(event: FormEvent) {
    event.preventDefault();
    setError("");
    setSubmitting(true);
    try {
      await acceptInvitation({ token, name, password });
      navigate("/app", { replace: true });
    } catch (caught) {
      setError(caught instanceof ApiError ? caught.message : "Falha ao aceitar convite.");
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <div className="auth-card">
      <p className="eyebrow">Convite para a equipe</p>
      <h2>Crie seu acesso</h2>
      {loading && <InlineLoader label="Validando convite" />}
      {error && <Alert>{error}</Alert>}
      {invitation && (
        <>
          <p className="muted">
            Você foi convidado para <strong>{invitation.company_name}</strong> com
            o e-mail <strong>{invitation.email}</strong>.
          </p>
          <form onSubmit={submit}>
            <FormField
              label="Seu nome"
              name="name"
              autoComplete="name"
              value={name}
              onChange={(event) => setName(event.target.value)}
              required
            />
            <FormField
              label="Crie uma senha"
              name="password"
              type="password"
              autoComplete="new-password"
              minLength={8}
              hint="Use pelo menos 8 caracteres."
              value={password}
              onChange={(event) => setPassword(event.target.value)}
              required
            />
            <button className="button button--primary" disabled={submitting}>
              {submitting ? "Criando acesso…" : "Aceitar convite"}
            </button>
          </form>
        </>
      )}
      {!loading && !invitation && (
        <Link className="button button--secondary" to="/login">
          Ir para o login
        </Link>
      )}
    </div>
  );
}

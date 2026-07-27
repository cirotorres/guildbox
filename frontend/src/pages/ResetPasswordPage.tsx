import { useState, type FormEvent } from "react";
import { Link, useNavigate, useSearchParams } from "react-router-dom";

import { authApi } from "../api/auth";
import { ApiError } from "../api/client";
import { Alert } from "../components/Feedback";
import { FormField } from "../components/FormField";

export function ResetPasswordPage() {
  const [params] = useSearchParams();
  const navigate = useNavigate();
  const token = params.get("token") ?? "";
  const [password, setPassword] = useState("");
  const [confirmation, setConfirmation] = useState("");
  const [error, setError] = useState("");
  const [submitting, setSubmitting] = useState(false);

  async function submit(event: FormEvent) {
    event.preventDefault();
    if (password !== confirmation) {
      setError("As senhas informadas não são iguais.");
      return;
    }
    setError("");
    setSubmitting(true);
    try {
      const result = await authApi.resetPassword(token, password);
      navigate("/login", { replace: true, state: { success: result.detail } });
    } catch (caught) {
      setError(caught instanceof ApiError ? caught.message : "Falha ao redefinir senha.");
    } finally {
      setSubmitting(false);
    }
  }

  if (!token) {
    return (
      <div className="auth-card">
        <h2>Link incompleto</h2>
        <Alert>O token de redefinição não foi encontrado neste link.</Alert>
        <Link className="button button--secondary" to="/recuperar-senha">
          Solicitar outro link
        </Link>
      </div>
    );
  }

  return (
    <div className="auth-card">
      <p className="eyebrow">Nova credencial</p>
      <h2>Escolha uma nova senha</h2>
      <p className="muted">O link será invalidado depois da alteração.</p>
      {error && <Alert>{error}</Alert>}
      <form onSubmit={submit}>
        <FormField
          label="Nova senha"
          name="password"
          type="password"
          autoComplete="new-password"
          minLength={8}
          value={password}
          onChange={(event) => setPassword(event.target.value)}
          required
        />
        <FormField
          label="Confirme a nova senha"
          name="confirmation"
          type="password"
          autoComplete="new-password"
          minLength={8}
          value={confirmation}
          onChange={(event) => setConfirmation(event.target.value)}
          required
        />
        <button className="button button--primary" disabled={submitting}>
          {submitting ? "Salvando…" : "Salvar nova senha"}
        </button>
      </form>
    </div>
  );
}

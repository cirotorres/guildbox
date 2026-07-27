import { useState, type FormEvent } from "react";
import { ArrowLeft } from "lucide-react";
import { Link } from "react-router-dom";

import { authApi } from "../api/auth";
import { ApiError } from "../api/client";
import { Alert } from "../components/Feedback";
import { FormField } from "../components/FormField";

export function ForgotPasswordPage() {
  const [email, setEmail] = useState("");
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");
  const [submitting, setSubmitting] = useState(false);

  async function submit(event: FormEvent) {
    event.preventDefault();
    setError("");
    setSubmitting(true);
    try {
      const result = await authApi.forgotPassword(email);
      setMessage(result.detail);
    } catch (caught) {
      setError(caught instanceof ApiError ? caught.message : "Falha ao solicitar o link.");
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <div className="auth-card">
      <Link className="back-link" to="/login">
        <ArrowLeft size={16} /> Voltar
      </Link>
      <p className="eyebrow">Recuperação de acesso</p>
      <h2>Redefina sua senha</h2>
      <p className="muted">
        Informe seu e-mail. Se ele estiver cadastrado, enviaremos as próximas
        instruções.
      </p>
      {message && <Alert tone="success">{message}</Alert>}
      {error && <Alert>{error}</Alert>}
      <form onSubmit={submit}>
        <FormField
          label="E-mail"
          name="email"
          type="email"
          autoComplete="email"
          value={email}
          onChange={(event) => setEmail(event.target.value)}
          required
        />
        <button className="button button--primary" disabled={submitting}>
          {submitting ? "Enviando…" : "Solicitar link"}
        </button>
      </form>
    </div>
  );
}

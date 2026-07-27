import { useState, type FormEvent } from "react";
import { Link, useNavigate } from "react-router-dom";

import { ApiError } from "../api/client";
import { useAuth } from "../auth/AuthContext";
import { Alert } from "../components/Feedback";
import { FormField } from "../components/FormField";

export function SignupPage() {
  const { signup } = useAuth();
  const navigate = useNavigate();
  const [form, setForm] = useState({
    company_name: "",
    owner_name: "",
    email: "",
    password: "",
  });
  const [error, setError] = useState("");
  const [submitting, setSubmitting] = useState(false);

  function update(field: keyof typeof form, value: string) {
    setForm((current) => ({ ...current, [field]: value }));
  }

  async function submit(event: FormEvent) {
    event.preventDefault();
    setError("");
    setSubmitting(true);
    try {
      await signup(form);
      navigate("/app", { replace: true });
    } catch (caught) {
      setError(
        caught instanceof ApiError ? caught.message : "Não foi possível criar a conta.",
      );
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <div className="auth-card">
      <p className="eyebrow">Comece a configurar</p>
      <h2>Crie sua conta</h2>
      <p className="muted">Cadastre sua empresa e o primeiro usuário proprietário.</p>
      {error && <Alert>{error}</Alert>}
      <form onSubmit={submit}>
        <FormField
          label="Nome da empresa"
          name="company_name"
          autoComplete="organization"
          value={form.company_name}
          onChange={(event) => update("company_name", event.target.value)}
          required
        />
        <FormField
          label="Seu nome"
          name="owner_name"
          autoComplete="name"
          value={form.owner_name}
          onChange={(event) => update("owner_name", event.target.value)}
          required
        />
        <FormField
          label="E-mail"
          name="email"
          type="email"
          autoComplete="email"
          value={form.email}
          onChange={(event) => update("email", event.target.value)}
          required
        />
        <FormField
          label="Senha"
          name="password"
          type="password"
          autoComplete="new-password"
          minLength={8}
          hint="Use pelo menos 8 caracteres."
          value={form.password}
          onChange={(event) => update("password", event.target.value)}
          required
        />
        <button className="button button--primary" disabled={submitting}>
          {submitting ? "Criando conta…" : "Criar conta"}
        </button>
      </form>
      <p className="auth-switch">
        Já tem uma conta? <Link to="/login">Entrar</Link>
      </p>
    </div>
  );
}

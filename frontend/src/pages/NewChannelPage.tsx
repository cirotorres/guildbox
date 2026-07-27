import { ArrowLeft, Instagram, ShieldCheck } from "lucide-react";
import { useState, type FormEvent } from "react";
import { Link, useNavigate } from "react-router-dom";

import { ApiError } from "../api/client";
import { channelsApi } from "../api/channels";
import { Alert } from "../components/Feedback";
import { FormField } from "../components/FormField";
import { PageHeader } from "../components/PageElements";

export function NewChannelPage() {
  const navigate = useNavigate();
  const [name, setName] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState("");

  async function submit(event: FormEvent) {
    event.preventDefault();
    setSubmitting(true);
    setError("");
    try {
      const channel = await channelsApi.create(name.trim());
      navigate(`/app/canais/${channel.id}`, {
        replace: true,
        state: { success: "Canal lógico cadastrado." },
      });
    } catch (caught) {
      setError(caught instanceof ApiError ? caught.message : "Falha ao cadastrar canal.");
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <div className="workspace-page workspace-page--narrow">
      <Link className="back-link" to="/app/canais">
        <ArrowLeft size={16} />
        Voltar para canais
      </Link>
      <PageHeader
        eyebrow="Novo canal"
        title="Cadastrar Instagram"
        description="Crie o registro interno que será usado por conversas e Funcionários Virtuais."
      />
      {error && <Alert>{error}</Alert>}
      <section className="panel creation-card">
        <div className="channel-type-choice">
          <span className="platform-icon platform-icon--large">
            <Instagram />
          </span>
          <div>
            <strong>Instagram</strong>
            <p>Único tipo de canal habilitado neste MVP.</p>
          </div>
          <ShieldCheck />
        </div>
        <form onSubmit={submit}>
          <FormField
            label="Nome interno do canal"
            name="channel_name"
            maxLength={255}
            placeholder="Ex.: Instagram Studio Centro"
            hint="Use um nome que ajude sua equipe a identificar a conta."
            value={name}
            onChange={(event) => setName(event.target.value)}
            required
          />
          <Alert tone="info">
            Esta ação não acessa a Zernio nem conecta uma conta externa. O canal
            será criado desabilitado e poderá ser configurado na próxima tela.
          </Alert>
          <div className="form-actions">
            <Link className="button button--secondary" to="/app/canais">
              Cancelar
            </Link>
            <button className="button button--primary" disabled={submitting}>
              {submitting ? "Cadastrando…" : "Cadastrar canal"}
            </button>
          </div>
        </form>
      </section>
    </div>
  );
}

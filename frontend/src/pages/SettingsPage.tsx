import { Building2, KeyRound, ShieldCheck, UserRound } from "lucide-react";
import { useEffect, useState, type FormEvent } from "react";

import { ApiError } from "../api/client";
import { companiesApi } from "../api/companies";
import type { Company } from "../api/types";
import { useAuth } from "../auth/AuthContext";
import { Alert } from "../components/Feedback";
import { FormField } from "../components/FormField";
import { PageHeader, PageSkeleton } from "../components/PageElements";
import { CompanyProfileCard } from "../features/company/CompanyProfileCard";

export function SettingsPage() {
  const { user } = useAuth();
  const [company, setCompany] = useState<Company | null>(null);
  const [name, setName] = useState("");
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");
  const [success, setSuccess] = useState("");
  const isOwner = user?.role === "owner";

  useEffect(() => {
    companiesApi
      .getMine()
      .then((result) => {
        setCompany(result);
        setName(result.name);
      })
      .catch((caught) =>
        setError(caught instanceof ApiError ? caught.message : "Falha ao carregar empresa."),
      )
      .finally(() => setLoading(false));
  }, []);

  async function submit(event: FormEvent) {
    event.preventDefault();
    setError("");
    setSuccess("");
    setSaving(true);
    try {
      const updated = await companiesApi.updateMine(name.trim());
      setCompany(updated);
      setName(updated.name);
      setSuccess("Nome da empresa atualizado.");
    } catch (caught) {
      setError(caught instanceof ApiError ? caught.message : "Falha ao salvar empresa.");
    } finally {
      setSaving(false);
    }
  }

  return (
    <div className="workspace-page">
      <PageHeader
        eyebrow="Configurações"
        title="Empresa e acesso"
        description="Consulte os dados do espaço de trabalho e sua identidade na plataforma."
      />
      {loading && <PageSkeleton rows={3} />}
      {error && <Alert>{error}</Alert>}
      {success && <Alert tone="success">{success}</Alert>}
      {company && (
        <div className="settings-grid">
          <section className="panel settings-card">
            <div className="settings-card__heading">
              <span>
                <Building2 />
              </span>
              <div>
                <h2>Dados da empresa</h2>
                <p>O nome é usado para identificar seu espaço de trabalho.</p>
              </div>
            </div>
            <form onSubmit={submit}>
              <FormField
                label="Nome da empresa"
                name="company_name"
                maxLength={255}
                value={name}
                disabled={!isOwner}
                onChange={(event) => setName(event.target.value)}
                required
              />
              {!isOwner && (
                <p className="form-note">
                  Somente o proprietário pode alterar os dados da empresa.
                </p>
              )}
              {isOwner && (
                <button
                  className="button button--primary button--fit"
                  disabled={saving || name.trim() === company.name}
                >
                  {saving ? "Salvando…" : "Salvar alterações"}
                </button>
              )}
            </form>
          </section>

          <CompanyProfileCard isOwner={isOwner} />

          <section className="panel settings-card">
            <div className="settings-card__heading">
              <span>
                <UserRound />
              </span>
              <div>
                <h2>Seu acesso</h2>
                <p>Informações obtidas da sessão autenticada.</p>
              </div>
            </div>
            <dl className="profile-details">
              <div>
                <dt>Nome</dt>
                <dd>{user?.name}</dd>
              </div>
              <div>
                <dt>E-mail</dt>
                <dd>{user?.email}</dd>
              </div>
              <div>
                <dt>Papel</dt>
                <dd>
                  <ShieldCheck size={16} />
                  {isOwner ? "Proprietário" : "Operador"}
                </dd>
              </div>
            </dl>
          </section>

          <section className="panel settings-card settings-card--muted">
            <div className="settings-card__heading">
              <span>
                <KeyRound />
              </span>
              <div>
                <h2>Segurança</h2>
                <p>
                  A troca autenticada de senha será adicionada quando houver um
                  endpoint específico. A recuperação por e-mail já está disponível.
                </p>
              </div>
            </div>
          </section>
        </div>
      )}
    </div>
  );
}

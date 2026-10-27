import { Store } from "lucide-react";
import { useEffect, useState, type FormEvent } from "react";

import { ApiError } from "../../api/client";
import { companiesApi } from "../../api/companies";
import type { CompanyProfile } from "../../api/types";
import { Alert } from "../../components/Feedback";
import { FormField } from "../../components/FormField";
import { StatusBadge } from "../../components/PageElements";
import {
  PROFILE_FIELD_DEFINITIONS,
  type ProfileDraft,
  draftToProfile,
  profileToDraft,
} from "./profileFields";

export function CompanyProfileCard({ isOwner }: { isOwner: boolean }) {
  const [profile, setProfile] = useState<CompanyProfile | null>(null);
  const [draft, setDraft] = useState<ProfileDraft | null>(null);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");
  const [success, setSuccess] = useState("");

  useEffect(() => {
    companiesApi
      .getProfile()
      .then((result) => {
        setProfile(result);
        setDraft(profileToDraft(result));
      })
      .catch((caught) =>
        setError(caught instanceof ApiError ? caught.message : "Falha ao carregar o Perfil."),
      );
  }, []);

  async function submit(event: FormEvent) {
    event.preventDefault();
    if (!draft) return;
    setSaving(true);
    setError("");
    setSuccess("");
    try {
      const updated = await companiesApi.updateProfile(draftToProfile(draft));
      setProfile(updated);
      setDraft(profileToDraft(updated));
      setSuccess("Perfil da empresa atualizado.");
    } catch (caught) {
      setError(caught instanceof ApiError ? caught.message : "Falha ao salvar o Perfil.");
    } finally {
      setSaving(false);
    }
  }

  return (
    <section className="panel settings-card settings-card--wide">
      <div className="settings-card__heading">
        <span>
          <Store />
        </span>
        <div>
          <h2>Perfil da empresa</h2>
          <p>
            Fatos que todos os Funcionários Virtuais podem informar ao cliente: nome,
            endereço, horário, pagamento e contatos.
          </p>
        </div>
        {profile && <StatusBadge tone="neutral">{profile.completion}% completo</StatusBadge>}
      </div>
      {error && <Alert>{error}</Alert>}
      {success && <Alert tone="success">{success}</Alert>}
      {draft && (
        <form onSubmit={submit}>
          {PROFILE_FIELD_DEFINITIONS.map((field) =>
            field.kind === "text" ? (
              <FormField
                key={field.key}
                label={field.label}
                name={`profile_${field.key}`}
                maxLength={field.maxLength}
                value={draft[field.key]}
                disabled={!isOwner || saving}
                onChange={(event) => setDraft({ ...draft, [field.key]: event.target.value })}
              />
            ) : (
              <label className="form-field" key={field.key}>
                <span>{field.label}</span>
                <textarea
                  rows={field.kind === "list" ? 3 : 2}
                  maxLength={field.maxLength}
                  value={draft[field.key]}
                  disabled={!isOwner || saving}
                  onChange={(event) => setDraft({ ...draft, [field.key]: event.target.value })}
                />
                {field.kind === "list" && (
                  <small>Um item por linha, até {field.maxItems} itens.</small>
                )}
              </label>
            ),
          )}
          {!isOwner && (
            <p className="form-note">Somente o proprietário pode alterar o Perfil.</p>
          )}
          {isOwner && (
            <button className="button button--primary button--fit" disabled={saving}>
              {saving ? "Salvando…" : "Salvar Perfil"}
            </button>
          )}
        </form>
      )}
    </section>
  );
}

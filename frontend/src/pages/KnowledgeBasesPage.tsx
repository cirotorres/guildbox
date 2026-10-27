import { Archive, ArrowRight, BookOpen, ClipboardList, Plus, RotateCcw } from "lucide-react";
import { useCallback, useEffect, useState, type FormEvent } from "react";
import { Link, useLocation } from "react-router-dom";

import { ApiError } from "../api/client";
import { companiesApi } from "../api/companies";
import { knowledgeApi } from "../api/knowledge";
import type { KnowledgeBase } from "../api/types";
import { useAuth } from "../auth/AuthContext";
import { Alert } from "../components/Feedback";
import { FormField } from "../components/FormField";
import {
  EmptyPanel,
  PageHeader,
  PageSkeleton,
  StatusBadge,
} from "../components/PageElements";

export function KnowledgeBasesPage() {
  const { user } = useAuth();
  const location = useLocation();
  const [bases, setBases] = useState<KnowledgeBase[]>([]);
  const [showArchived, setShowArchived] = useState(false);
  const [creating, setCreating] = useState(false);
  const [showCreate, setShowCreate] = useState(false);
  const [name, setName] = useState("");
  const [description, setDescription] = useState("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [success, setSuccess] = useState(
    (location.state as { success?: string } | null)?.success ?? "",
  );
  const isOwner = user?.role === "owner";
  const [profileCompletion, setProfileCompletion] = useState<number | null>(null);

  useEffect(() => {
    companiesApi
      .getProfile()
      .then((profile) => setProfileCompletion(profile.completion))
      .catch(() => setProfileCompletion(null));
  }, []);

  const load = useCallback(async () => {
    setLoading(true);
    setError("");
    try {
      setBases(await knowledgeApi.listBases(showArchived));
    } catch (caught) {
      setError(caught instanceof ApiError ? caught.message : "Falha ao carregar Bases.");
    } finally {
      setLoading(false);
    }
  }, [showArchived]);

  useEffect(() => {
    void load();
  }, [load]);

  async function create(event: FormEvent) {
    event.preventDefault();
    setCreating(true);
    setError("");
    setSuccess("");
    try {
      const base = await knowledgeApi.createBase({
        name: name.trim(),
        description: description.trim() || null,
      });
      setBases((current) => [base, ...current]);
      setName("");
      setDescription("");
      setShowCreate(false);
      setSuccess("Base de Conhecimento criada.");
    } catch (caught) {
      setError(caught instanceof ApiError ? caught.message : "Falha ao criar Base.");
    } finally {
      setCreating(false);
    }
  }

  async function toggleStatus(base: KnowledgeBase) {
    setError("");
    setSuccess("");
    try {
      const updated = await knowledgeApi.updateBase(base.id, {
        status: base.status === "active" ? "archived" : "active",
      });
      setBases((current) =>
        showArchived
          ? current.map((item) => (item.id === updated.id ? updated : item))
          : current.filter((item) => item.id !== updated.id),
      );
      setSuccess(
        updated.status === "active"
          ? "Base restaurada."
          : "Base arquivada. Ela deixou de participar das respostas.",
      );
    } catch (caught) {
      setError(
        caught instanceof ApiError
          ? caught.message
          : "Não foi possível alterar o estado da Base.",
      );
    }
  }

  return (
    <div className="workspace-page">
      <PageHeader
        eyebrow="Conhecimento"
        title="Bases de Conhecimento"
        description="Organize políticas, perguntas, catálogo e documentos que fundamentam seus Funcionários Virtuais."
        actions={
          isOwner ? (
            <button
              className="button button--secondary"
              type="button"
              onClick={() => setShowCreate((current) => !current)}
            >
              <Plus size={18} /> Nova Base
            </button>
          ) : undefined
        }
      />
      {error && <Alert>{error}</Alert>}
      {success && <Alert tone="success">{success}</Alert>}

      <section className="panel company-onboarding-card">
        <span>
          <ClipboardList />
        </span>
        <div>
          <h2>Contar sobre a empresa</h2>
          <p>
            {profileCompletion === null
              ? "Responda o onboarding guiado para preencher o Perfil da Empresa."
              : `Perfil ${profileCompletion}% preenchido`}
          </p>
        </div>
        <Link className="button button--primary" to="/app/conhecimento/onboarding">
          Contar sobre a empresa
        </Link>
      </section>

      {showCreate && (
        <section className="panel create-base-panel">
          <div>
            <BookOpen />
            <div>
              <h2>Criar Base</h2>
              <p>Use uma Base para agrupar informações com a mesma finalidade.</p>
            </div>
          </div>
          <form onSubmit={create}>
            <FormField
              label="Nome"
              name="base_name"
              maxLength={255}
              value={name}
              onChange={(event) => setName(event.target.value)}
              required
            />
            <label className="form-field">
              <span>Descrição</span>
              <textarea
                rows={3}
                maxLength={5000}
                value={description}
                onChange={(event) => setDescription(event.target.value)}
              />
            </label>
            <div className="form-actions">
              <button
                className="button button--secondary"
                type="button"
                onClick={() => setShowCreate(false)}
              >
                Cancelar
              </button>
              <button className="button button--primary" disabled={creating}>
                {creating ? "Criando…" : "Criar Base"}
              </button>
            </div>
          </form>
        </section>
      )}

      <label className="archive-filter">
        <input
          type="checkbox"
          checked={showArchived}
          onChange={(event) => setShowArchived(event.target.checked)}
        />
        Mostrar Bases arquivadas
      </label>

      {loading ? (
        <PageSkeleton rows={4} />
      ) : bases.length === 0 ? (
        <section className="panel">
          <EmptyPanel
            icon={<BookOpen />}
            title={showArchived ? "Nenhuma Base encontrada" : "Comece pelo conhecimento"}
            description={
              isOwner
                ? "Crie uma Base para cadastrar as informações usadas nas respostas."
                : "O proprietário ainda não criou Bases de Conhecimento."
            }
            action={
              isOwner && !showArchived ? (
                <button
                  className="button button--primary"
                  type="button"
                  onClick={() => setShowCreate(true)}
                >
                  Criar primeira Base
                </button>
              ) : undefined
            }
          />
        </section>
      ) : (
        <section className="knowledge-base-grid">
          {bases.map((base) => (
            <article
              className={`knowledge-base-card${
                base.status === "archived" ? " knowledge-base-card--archived" : ""
              }`}
              key={base.id}
            >
              <header>
                <span>
                  <BookOpen />
                </span>
                <div>
                  {base.is_primary && <StatusBadge tone="success">Principal</StatusBadge>}
                  <StatusBadge tone={base.status === "active" ? "success" : "neutral"}>
                    {base.status === "active" ? "Ativa" : "Arquivada"}
                  </StatusBadge>
                </div>
              </header>
              <h2>{base.name}</h2>
              <p>{base.description || "Sem descrição."}</p>
              <div className="base-version">Conteúdo v{base.content_version}</div>
              <div className="knowledge-base-card__actions">
                <Link to={`/app/conhecimento/${base.id}`}>
                  Abrir Base <ArrowRight size={16} />
                </Link>
                {isOwner && (
                  <button type="button" onClick={() => void toggleStatus(base)}>
                    {base.status === "active" ? (
                      <>
                        <Archive size={15} /> Arquivar
                      </>
                    ) : (
                      <>
                        <RotateCcw size={15} /> Restaurar
                      </>
                    )}
                  </button>
                )}
              </div>
            </article>
          ))}
        </section>
      )}
    </div>
  );
}

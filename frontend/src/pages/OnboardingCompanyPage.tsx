import { ArrowLeft, ArrowRight, ClipboardList, Plus, Rocket } from "lucide-react";
import { Link, useNavigate } from "react-router-dom";

import { useAuth } from "../auth/AuthContext";
import { Alert } from "../components/Feedback";
import { EmptyPanel, PageHeader, PageSkeleton } from "../components/PageElements";
import { OnboardingPreview } from "../features/onboarding/OnboardingPreview";
import { OnboardingQuestionField } from "../features/onboarding/OnboardingQuestionField";
import { useOnboardingRun } from "../features/onboarding/useOnboardingRun";

export function OnboardingCompanyPage() {
  const { user } = useAuth();
  const navigate = useNavigate();
  const onboarding = useOnboardingRun();
  const { sections, step, lastStep, preview, readOnly, run, busy, missingRequired } =
    onboarding;
  const isOwner = user?.role === "owner";
  const editable = isOwner && !readOnly;
  const onReview = step === lastStep;

  async function publish() {
    const result = await onboarding.publish();
    if (result?.run.published_base_id) {
      navigate(`/app/conhecimento/${result.run.published_base_id}`, {
        state: { success: "Perfil e conhecimento publicados na Base principal" },
      });
    }
  }

  if (onboarding.loading) return <PageSkeleton rows={5} />;
  if (!onboarding.template) {
    return (
      <EmptyPanel
        icon={<ClipboardList />}
        title="Template indisponível"
        description={onboarding.error || "Não foi possível carregar as perguntas."}
      />
    );
  }

  const section = sections[step];
  const missingByCode = new Map(
    missingRequired.map((item) => [item.code, `${item.sectionTitle}: campo obrigatório.`]),
  );

  return (
    <div className="workspace-page onboarding-page">
      <Link className="back-link" to="/app/conhecimento">
        <ArrowLeft size={16} /> Voltar para Conhecimento
      </Link>
      <PageHeader
        eyebrow="Conhecimento"
        title="Contar sobre a empresa"
        description="Responda uma etapa por vez. O rascunho é salvo a cada etapa e a publicação preenche o Perfil da Empresa e a Base principal."
      />
      {onboarding.error && <Alert>{onboarding.error}</Alert>}
      {readOnly && (
        <Alert tone="info">
          Este onboarding já foi publicado. Crie uma nova revisão para alterar as respostas.
        </Alert>
      )}

      <nav className="onboarding-steps" aria-label="Etapas do onboarding">
        <p>
          Etapa {Math.min(step + 1, lastStep + 1)} de {lastStep + 1}
        </p>
        <ol>
          {[...sections.map((item) => item.title), "Revisão"].map((title, index) => (
            <li key={title} aria-current={index === step ? "step" : undefined}>
              <button
                className={index === step ? "onboarding-steps__current" : undefined}
                disabled={busy}
                type="button"
                onClick={() => void onboarding.goToStep(index)}
              >
                {title}
              </button>
            </li>
          ))}
        </ol>
      </nav>

      {!onReview && section && (
        <section className="knowledge-onboarding-section" key={section.code}>
          <header>
            <h3>{section.title}</h3>
            {section.description && <p>{section.description}</p>}
          </header>
          <div className="knowledge-onboarding-section__questions">
            {section.questions.map((question) => (
              <OnboardingQuestionField
                key={question.code}
                question={question}
                value={onboarding.answers[question.code] ?? ""}
                disabled={!editable || busy}
                error={missingByCode.get(question.code)}
                onChange={(value) => onboarding.setAnswer(question.code, value)}
              />
            ))}
          </div>
        </section>
      )}

      {onReview && (
        <>
          {missingRequired.length > 0 && editable && (
            <Alert tone="warning">
              Campos obrigatórios pendentes:{" "}
              {missingRequired.map((item) => item.label).join(", ")}.
            </Alert>
          )}
          {preview ? (
            <OnboardingPreview preview={preview} />
          ) : (
            <p className="form-note">Responda as etapas para ver a revisão.</p>
          )}
        </>
      )}

      <div className="knowledge-onboarding__actions">
        {step > 0 && (
          <button
            className="button button--secondary"
            disabled={busy}
            type="button"
            onClick={() => void onboarding.previousStep()}
          >
            <ArrowLeft size={16} /> Anterior
          </button>
        )}
        {!onReview && (
          <button
            className="button button--primary"
            disabled={busy}
            type="button"
            onClick={() => void onboarding.nextStep()}
          >
            Próximo <ArrowRight size={16} />
          </button>
        )}
        {onReview && editable && (
          <button
            className="button button--primary"
            disabled={busy || missingRequired.length > 0 || !run}
            type="button"
            onClick={() => void publish()}
          >
            <Rocket size={16} /> Publicar
          </button>
        )}
        {readOnly && isOwner && (
          <button
            className="button button--primary"
            disabled={busy}
            type="button"
            onClick={() => void onboarding.createRevision()}
          >
            <Plus size={16} /> Criar nova revisão
          </button>
        )}
      </div>
    </div>
  );
}

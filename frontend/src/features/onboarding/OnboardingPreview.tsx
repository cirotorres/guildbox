import { CheckCircle2 } from "lucide-react";

import type {
  CompanyProfileField,
  KnowledgeOnboardingPreview,
  KnowledgeOnboardingPreviewCatalogItem,
} from "../../api/types";
import { Alert } from "../../components/Feedback";
import { StatusBadge } from "../../components/PageElements";
import { PROFILE_FIELD_DEFINITIONS } from "../company/profileFields";
import { policyCategoryLabels } from "../knowledge/policyCategories";
import { completionBand } from "./answers";

function formatCatalog(item: KnowledgeOnboardingPreviewCatalogItem) {
  return [
    item.kind === "service" ? "Serviço" : "Produto",
    item.description,
    item.price_amount
      ? `Preço: ${item.currency} ${item.price_amount}`
      : item.price_mode === "on_request"
        ? "Preço: sob consulta"
        : null,
    item.duration_minutes ? `Duração: ${item.duration_minutes} min` : null,
    item.kind === "service" && item.requires_scheduling ? "Exige agendamento" : null,
  ]
    .filter(Boolean)
    .join(" · ");
}

function PreviewBlock({
  title,
  items,
}: {
  title: string;
  items: Array<{ key: string; title: string; body: string; empty?: boolean }>;
}) {
  return (
    <article>
      <h4>
        {title} <span>{items.filter((item) => !item.empty).length}</span>
      </h4>
      {items.length === 0 ? (
        <p>Nenhum item gerado.</p>
      ) : (
        items.map((item) => (
          <div className={item.empty ? "onboarding-preview__empty" : undefined} key={item.key}>
            <strong>{item.title}</strong>
            <p>{item.body}</p>
          </div>
        ))
      )}
    </article>
  );
}

export function OnboardingPreview({ preview }: { preview: KnowledgeOnboardingPreview }) {
  const profileItems = PROFILE_FIELD_DEFINITIONS.map((field) => {
    const value = preview.company_profile?.[field.key as CompanyProfileField];
    const filled = Array.isArray(value) ? value.length > 0 : Boolean(value);
    return {
      key: field.key,
      title: field.label,
      body: filled ? (Array.isArray(value) ? value.join(", ") : String(value)) : "vazio",
      empty: !filled,
    };
  });
  const catalog = [...preview.services, ...preview.products];
  const behaviorPending = Object.keys(preview.agent_behavior ?? {}).length > 0;

  return (
    <section className="knowledge-onboarding-preview">
      <header>
        <div>
          <p className="eyebrow">Revisão</p>
          <h3>Conteúdo que será publicado</h3>
        </div>
        <StatusBadge tone={preview.completion_score >= 70 ? "success" : "neutral"}>
          <CheckCircle2 size={14} /> {preview.completion_score}% ·{" "}
          {completionBand(preview.completion_score)}
        </StatusBadge>
      </header>
      <div className="knowledge-onboarding-preview__grid">
        <PreviewBlock title="Perfil da empresa" items={profileItems} />
        <PreviewBlock
          title="Políticas"
          items={(preview.policies ?? []).map((item) => ({
            key: item.source_code,
            title: `${item.title} (${policyCategoryLabels[item.category]})`,
            body: item.content,
          }))}
        />
        <PreviewBlock
          title="FAQ"
          items={preview.faqs.map((item) => ({
            key: item.source_code,
            title: item.question,
            body: item.answer,
          }))}
        />
        <PreviewBlock
          title="Catálogo"
          items={catalog.map((item) => ({
            key: item.source_code,
            title: item.name,
            body: formatCatalog(item),
          }))}
        />
      </div>
      {behaviorPending && (
        <Alert tone="info">
          As respostas de comportamento serão aplicadas ao criar ou editar um Funcionário.
        </Alert>
      )}
      {preview.skipped.length > 0 && (
        <Alert tone="warning">
          <strong>Lacunas:</strong> {preview.skipped.join(" ")}
        </Alert>
      )}
    </section>
  );
}

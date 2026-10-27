import { Sparkles } from "lucide-react";

import type {
  KnowledgeOnboardingQuestionDefinition,
  KnowledgeOnboardingSectionDefinition,
} from "../../api/types";
import { OnboardingQuestionField } from "../onboarding/OnboardingQuestionField";
import { type AgentDraft, BEHAVIOR_DRAFT_FIELDS, type BehaviorField } from "./agentForm";

function draftKey(question: KnowledgeOnboardingQuestionDefinition) {
  const field = question.target?.field as BehaviorField | undefined;
  return field && field in BEHAVIOR_DRAFT_FIELDS ? BEHAVIOR_DRAFT_FIELDS[field] : null;
}

/** Valor atual fora das opções (ex.: tom personalizado) continua selecionável. */
function withCurrentOption(question: KnowledgeOnboardingQuestionDefinition, value: string) {
  if (
    question.type !== "single_select" ||
    !value ||
    question.options.some((option) => option.value === value)
  ) {
    return question;
  }
  return { ...question, options: [{ value, label: value }, ...question.options] };
}

export function AgentBehaviorStep({
  section,
  draft,
  disabled,
  suggestedDisclosure,
  onChange,
}: {
  section: KnowledgeOnboardingSectionDefinition;
  draft: AgentDraft;
  disabled: boolean;
  suggestedDisclosure?: string | null;
  onChange: (draft: AgentDraft) => void;
}) {
  return (
    <div className="knowledge-onboarding-section__questions">
      {section.questions.map((question) => {
        const key = draftKey(question);
        if (!key) return null;
        const value = String(draft[key] ?? "");
        return (
          <div key={question.code}>
            <OnboardingQuestionField
              question={withCurrentOption(question, value)}
              value={value}
              disabled={disabled}
              onChange={(next) => onChange({ ...draft, [key]: next })}
            />
            {key === "disclosure" && suggestedDisclosure && (
              <button
                className="button button--ghost"
                disabled={disabled}
                type="button"
                onClick={() => onChange({ ...draft, disclosure: suggestedDisclosure })}
              >
                <Sparkles size={14} /> Usar sugestão
              </button>
            )}
          </div>
        );
      })}
    </div>
  );
}

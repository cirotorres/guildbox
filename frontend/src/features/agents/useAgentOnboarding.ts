import { useEffect, useState } from "react";

import { agentsApi } from "../../api/agents";
import { knowledgeApi } from "../../api/knowledge";
import type {
  AgentSuggestions,
  KnowledgeOnboardingRun,
  KnowledgeOnboardingSectionDefinition,
} from "../../api/types";

/**
 * Contexto do onboarding para o formulário do Funcionário: perguntas de
 * comportamento do template, sugestões do Perfil e o run publicado com
 * comportamento pendente. Falhas aqui não bloqueiam o formulário.
 */
export function useAgentOnboarding(enabled: boolean) {
  const [behaviorSection, setBehaviorSection] =
    useState<KnowledgeOnboardingSectionDefinition | null>(null);
  const [suggestions, setSuggestions] = useState<AgentSuggestions | null>(null);
  const [pendingRun, setPendingRun] = useState<KnowledgeOnboardingRun | null>(null);

  useEffect(() => {
    let active = true;
    void Promise.allSettled([
      knowledgeApi.getOnboardingTemplate(),
      agentsApi.suggestions(),
      enabled ? knowledgeApi.listCompanyOnboardingRuns() : Promise.resolve([]),
    ]).then(([template, suggested, runs]) => {
      if (!active) return;
      if (template.status === "fulfilled") {
        setBehaviorSection(
          template.value.sections.find((section) => section.scope === "agent") ?? null,
        );
      }
      if (suggested.status === "fulfilled") setSuggestions(suggested.value);
      if (runs.status === "fulfilled") {
        const latestPublished = runs.value.find((run) => run.status === "published");
        setPendingRun(latestPublished?.agent_behavior_pending ? latestPublished : null);
      }
    });
    return () => {
      active = false;
    };
  }, [enabled]);

  return { behaviorSection, suggestions, pendingRun };
}

import type {
  KnowledgeOnboardingQuestionDefinition,
  KnowledgeOnboardingTemplateDefinition,
} from "../../../../api/types";

export function question(
  overrides: Partial<KnowledgeOnboardingQuestionDefinition>,
): KnowledgeOnboardingQuestionDefinition {
  return {
    code: "business.public_name",
    label: "Nome público",
    help_text: null,
    type: "short_text",
    required: false,
    max_length: 120,
    max_items: null,
    placeholder: null,
    options: [],
    destinations: [],
    target: { type: "company_profile", field: "public_name", kind: null, category: null },
    ...overrides,
  };
}

export const templateFixture: KnowledgeOnboardingTemplateDefinition = {
  code: "default_business_v2",
  version: 2,
  title: "Onboarding padrão",
  description: null,
  sections: [
    {
      code: "business_identity",
      title: "Identidade da empresa",
      description: null,
      scope: "company",
      questions: [question({ code: "business.public_name", label: "Qual é o nome público?" })],
    },
    {
      code: "customer_policies",
      title: "Políticas para o cliente",
      description: null,
      scope: "company",
      questions: [
        question({
          code: "policy.cancellation",
          label: "Qual é a política de cancelamento?",
          type: "long_text",
          target: { type: "knowledge", field: null, kind: "policy", category: "cancellation" },
        }),
      ],
    },
    {
      code: "agent_behavior",
      title: "Comportamento do Funcionário Virtual",
      description: null,
      scope: "agent",
      questions: [
        question({
          code: "agent.tone",
          label: "Qual tom o assistente deve usar?",
          type: "single_select",
          options: [
            { value: "cordial, simples e objetivo", label: "Cordial e objetivo" },
            { value: "acolhedor e consultivo", label: "Acolhedor e consultivo" },
          ],
          target: { type: "agent", field: "communication_tone", kind: null, category: null },
        }),
      ],
    },
  ],
};

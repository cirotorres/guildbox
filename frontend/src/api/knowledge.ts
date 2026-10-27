import { apiRequest } from "./client";
import type {
  FAQ,
  KnowledgeBase,
  KnowledgeOnboardingAnswers,
  KnowledgeOnboardingPreview,
  KnowledgeOnboardingPublishResult,
  KnowledgeOnboardingRun,
  KnowledgeOnboardingTemplateDefinition,
  KnowledgeStructuredIndexResult,
  Policy,
  PolicyPayload,
  Product,
  ProductPayload,
  Service,
  ServicePayload,
} from "./types";

export const CURRENT_ONBOARDING_TEMPLATE = {
  code: "default_business_v2",
  version: 2,
} as const;

export const knowledgeApi = {
  listOnboardingTemplates() {
    return apiRequest<KnowledgeOnboardingTemplateDefinition[]>(
      "/knowledge/onboarding-templates",
    );
  },

  getOnboardingTemplate(templateCode = CURRENT_ONBOARDING_TEMPLATE.code) {
    return apiRequest<KnowledgeOnboardingTemplateDefinition>(
      `/knowledge/onboarding-templates/${templateCode}`,
    );
  },

  listCompanyOnboardingRuns() {
    return apiRequest<KnowledgeOnboardingRun[]>("/knowledge/onboarding-runs");
  },

  createCompanyOnboardingRun(answers: KnowledgeOnboardingAnswers) {
    return apiRequest<KnowledgeOnboardingRun>("/knowledge/onboarding-runs", {
      method: "POST",
      body: JSON.stringify({
        template_code: CURRENT_ONBOARDING_TEMPLATE.code,
        template_version: CURRENT_ONBOARDING_TEMPLATE.version,
        answers,
      }),
    });
  },

  updateCompanyOnboardingRun(runId: string, answers: KnowledgeOnboardingAnswers) {
    return apiRequest<KnowledgeOnboardingRun>(`/knowledge/onboarding-runs/${runId}`, {
      method: "PATCH",
      body: JSON.stringify({ answers }),
    });
  },

  previewCompanyOnboardingRun(runId: string) {
    return apiRequest<KnowledgeOnboardingPreview>(
      `/knowledge/onboarding-runs/${runId}/preview`,
      { method: "POST" },
    );
  },

  publishCompanyOnboardingRun(runId: string) {
    return apiRequest<KnowledgeOnboardingPublishResult>(
      `/knowledge/onboarding-runs/${runId}/publish`,
      { method: "POST" },
    );
  },

  createOnboardingRevision(runId: string) {
    return apiRequest<KnowledgeOnboardingRun>(`/knowledge/onboarding-runs/${runId}/revisions`, {
      method: "POST",
    });
  },

  listBases(includeArchived = false) {
    return apiRequest<KnowledgeBase[]>(
      `/knowledge/bases?include_archived=${includeArchived}`,
    );
  },

  getBase(baseId: string) {
    return apiRequest<KnowledgeBase>(`/knowledge/bases/${baseId}`);
  },

  createBase(data: { name: string; description: string | null }) {
    return apiRequest<KnowledgeBase>("/knowledge/bases", {
      method: "POST",
      body: JSON.stringify(data),
    });
  },

  updateBase(
    baseId: string,
    changes: {
      name?: string;
      description?: string | null;
      status?: string;
      is_primary?: true;
    },
  ) {
    return apiRequest<KnowledgeBase>(`/knowledge/bases/${baseId}`, {
      method: "PATCH",
      body: JSON.stringify(changes),
    });
  },

  listOnboardingRuns(baseId: string) {
    return apiRequest<KnowledgeOnboardingRun[]>(
      `/knowledge/bases/${baseId}/onboarding-runs`,
    );
  },

  createOnboardingRun(
    baseId: string,
    data: {
      template_code: string;
      template_version: number;
      answers: KnowledgeOnboardingAnswers;
    },
  ) {
    return apiRequest<KnowledgeOnboardingRun>(
      `/knowledge/bases/${baseId}/onboarding-runs`,
      {
        method: "POST",
        body: JSON.stringify(data),
      },
    );
  },

  updateOnboardingRun(
    baseId: string,
    runId: string,
    answers: KnowledgeOnboardingAnswers,
  ) {
    return apiRequest<KnowledgeOnboardingRun>(
      `/knowledge/bases/${baseId}/onboarding-runs/${runId}`,
      {
        method: "PATCH",
        body: JSON.stringify({ answers }),
      },
    );
  },

  previewOnboardingRun(baseId: string, runId: string) {
    return apiRequest<KnowledgeOnboardingPreview>(
      `/knowledge/bases/${baseId}/onboarding-runs/${runId}/preview`,
      { method: "POST" },
    );
  },

  publishOnboardingRun(baseId: string, runId: string) {
    return apiRequest<KnowledgeOnboardingPublishResult>(
      `/knowledge/bases/${baseId}/onboarding-runs/${runId}/publish`,
      { method: "POST" },
    );
  },

  indexStructuredKnowledge(baseId: string) {
    return apiRequest<KnowledgeStructuredIndexResult>(
      `/knowledge/bases/${baseId}/structured-index`,
      { method: "POST" },
    );
  },

  listPolicies(baseId: string, includeArchived = true) {
    return apiRequest<Policy[]>(
      `/knowledge/bases/${baseId}/policies?include_archived=${includeArchived}`,
    );
  },

  createPolicy(baseId: string, data: PolicyPayload) {
    return apiRequest<Policy>(`/knowledge/bases/${baseId}/policies`, {
      method: "POST",
      body: JSON.stringify(data),
    });
  },

  updatePolicy(
    policyId: string,
    changes: Partial<PolicyPayload & { status: string }>,
  ) {
    return apiRequest<Policy>(`/knowledge/policies/${policyId}`, {
      method: "PATCH",
      body: JSON.stringify(changes),
    });
  },

  listFaqs(baseId: string, includeArchived = true) {
    return apiRequest<FAQ[]>(
      `/knowledge/bases/${baseId}/faqs?include_archived=${includeArchived}`,
    );
  },

  createFaq(baseId: string, data: { question: string; answer: string }) {
    return apiRequest<FAQ>(`/knowledge/bases/${baseId}/faqs`, {
      method: "POST",
      body: JSON.stringify(data),
    });
  },

  updateFaq(
    faqId: string,
    changes: Partial<{ question: string; answer: string; status: string }>,
  ) {
    return apiRequest<FAQ>(`/knowledge/faqs/${faqId}`, {
      method: "PATCH",
      body: JSON.stringify(changes),
    });
  },

  listProducts(baseId: string, includeArchived = true) {
    return apiRequest<Product[]>(
      `/knowledge/bases/${baseId}/products?include_archived=${includeArchived}`,
    );
  },

  createProduct(baseId: string, data: ProductPayload) {
    return apiRequest<Product>(`/knowledge/bases/${baseId}/products`, {
      method: "POST",
      body: JSON.stringify(data),
    });
  },

  updateProduct(productId: string, changes: Partial<ProductPayload & { status: string }>) {
    return apiRequest<Product>(`/knowledge/products/${productId}`, {
      method: "PATCH",
      body: JSON.stringify(changes),
    });
  },

  listServices(baseId: string, includeArchived = true) {
    return apiRequest<Service[]>(
      `/knowledge/bases/${baseId}/services?include_archived=${includeArchived}`,
    );
  },

  createService(baseId: string, data: ServicePayload) {
    return apiRequest<Service>(`/knowledge/bases/${baseId}/services`, {
      method: "POST",
      body: JSON.stringify(data),
    });
  },

  updateService(serviceId: string, changes: Partial<ServicePayload & { status: string }>) {
    return apiRequest<Service>(`/knowledge/services/${serviceId}`, {
      method: "PATCH",
      body: JSON.stringify(changes),
    });
  },
};

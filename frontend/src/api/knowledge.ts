import { apiRequest } from "./client";
import type {
  CompanyRule,
  FAQ,
  KnowledgeBase,
  KnowledgeOnboardingAnswers,
  KnowledgeOnboardingPreview,
  KnowledgeOnboardingPublishResult,
  KnowledgeOnboardingRun,
  KnowledgeOnboardingTemplateDefinition,
  KnowledgeStructuredIndexResult,
  Product,
  ProductPayload,
  Service,
  ServicePayload,
} from "./types";

export const knowledgeApi = {
  listOnboardingTemplates() {
    return apiRequest<KnowledgeOnboardingTemplateDefinition[]>(
      "/knowledge/onboarding-templates",
    );
  },

  getOnboardingTemplate(templateCode = "default_business_v1") {
    return apiRequest<KnowledgeOnboardingTemplateDefinition>(
      `/knowledge/onboarding-templates/${templateCode}`,
    );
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
    changes: { name?: string; description?: string | null; status?: string },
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

  listRules(baseId: string, includeArchived = true) {
    return apiRequest<CompanyRule[]>(
      `/knowledge/bases/${baseId}/rules?include_archived=${includeArchived}`,
    );
  },

  createRule(
    baseId: string,
    data: { title: string; instruction: string; priority: number },
  ) {
    return apiRequest<CompanyRule>(`/knowledge/bases/${baseId}/rules`, {
      method: "POST",
      body: JSON.stringify(data),
    });
  },

  updateRule(
    ruleId: string,
    changes: Partial<{
      title: string;
      instruction: string;
      priority: number;
      status: string;
    }>,
  ) {
    return apiRequest<CompanyRule>(`/knowledge/rules/${ruleId}`, {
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

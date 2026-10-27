import { apiRequest } from "./client";
import type {
  Agent,
  AgentChangeRequest,
  AgentCreatePayload,
  AgentSuggestions,
  AgentUpdatePayload,
  KnowledgeBase,
} from "./types";

export const agentsApi = {
  list(channelId?: string) {
    const query = channelId ? `?channel_id=${encodeURIComponent(channelId)}` : "";
    return apiRequest<Agent[]>(`/agents${query}`);
  },

  suggestions() {
    return apiRequest<AgentSuggestions>("/agents/suggestions");
  },

  get(agentId: string) {
    return apiRequest<Agent>(`/agents/${agentId}`);
  },

  create(data: AgentCreatePayload) {
    return apiRequest<Agent>("/agents", {
      method: "POST",
      body: JSON.stringify(data),
    });
  },

  update(agentId: string, changes: AgentUpdatePayload) {
    return apiRequest<Agent>(`/agents/${agentId}`, {
      method: "PATCH",
      body: JSON.stringify(changes),
    });
  },

  remove(agentId: string) {
    return apiRequest<void>(`/agents/${agentId}`, { method: "DELETE" });
  },

  activate(agentId: string) {
    return apiRequest<Agent>(`/agents/${agentId}/activate`, { method: "POST" });
  },

  pause(agentId: string) {
    return apiRequest<Agent>(`/agents/${agentId}/pause`, { method: "POST" });
  },

  listKnowledgeBases(agentId: string) {
    return apiRequest<KnowledgeBase[]>(`/agents/${agentId}/knowledge-bases`);
  },

  replaceKnowledgeBases(agentId: string, knowledgeBaseIds: string[]) {
    return apiRequest<KnowledgeBase[]>(`/agents/${agentId}/knowledge-bases`, {
      method: "PUT",
      body: JSON.stringify({ knowledge_base_ids: knowledgeBaseIds }),
    });
  },

  listChangeRequests(filters?: {
    status?: "pending" | "approved" | "rejected";
    agentId?: string;
  }) {
    const query = new URLSearchParams();
    if (filters?.status) query.set("request_status", filters.status);
    if (filters?.agentId) query.set("agent_id", filters.agentId);
    const suffix = query.size ? `?${query.toString()}` : "";
    return apiRequest<AgentChangeRequest[]>(`/agents/change-requests${suffix}`);
  },

  createChangeRequest(
    agentId: string,
    changes: AgentUpdatePayload & { knowledge_base_ids?: string[] },
  ) {
    return apiRequest<AgentChangeRequest>(`/agents/${agentId}/change-requests`, {
      method: "POST",
      body: JSON.stringify({ changes }),
    });
  },

  reviewChangeRequest(
    requestId: string,
    decision: "approve" | "reject",
    note?: string,
  ) {
    return apiRequest<AgentChangeRequest>(
      `/agents/change-requests/${requestId}/${decision}`,
      {
        method: "POST",
        body: JSON.stringify({ note: note?.trim() || null }),
      },
    );
  },
};

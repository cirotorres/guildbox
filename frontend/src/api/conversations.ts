import { apiRequest } from "./client";
import type {
  Conversation,
  ConversationMessage,
  ConversationStatus,
  Customer,
  HumanReplyResult,
} from "./types";

function conversationQuery(filters: {
  status?: ConversationStatus | "";
  channelId?: string;
  customerId?: string;
}) {
  const query = new URLSearchParams();
  if (filters.status) query.set("conversation_status", filters.status);
  if (filters.channelId) query.set("channel_id", filters.channelId);
  if (filters.customerId) query.set("customer_id", filters.customerId);
  const serialized = query.toString();
  return serialized ? `?${serialized}` : "";
}

export const conversationsApi = {
  list(
    filters: {
      status?: ConversationStatus | "";
      channelId?: string;
      customerId?: string;
    } = {},
  ) {
    return apiRequest<Conversation[]>(`/conversations${conversationQuery(filters)}`);
  },

  get(conversationId: string) {
    return apiRequest<Conversation>(`/conversations/${conversationId}`);
  },

  listCustomers() {
    return apiRequest<Customer[]>("/conversations/customers");
  },

  getCustomer(customerId: string) {
    return apiRequest<Customer>(`/conversations/customers/${customerId}`);
  },

  listMessages(conversationId: string, limit = 200) {
    return apiRequest<ConversationMessage[]>(
      `/conversations/${conversationId}/messages?limit=${limit}`,
    );
  },

  reply(conversationId: string, content: string, clientRequestId: string) {
    return apiRequest<HumanReplyResult>(
      `/conversations/${conversationId}/messages`,
      {
        method: "POST",
        body: JSON.stringify({
          content,
          client_request_id: clientRequestId,
        }),
      },
    );
  },

  requestHandoff(conversationId: string, reason: string) {
    return apiRequest<Conversation>(
      `/conversations/${conversationId}/request-handoff`,
      {
        method: "POST",
        body: JSON.stringify({ reason }),
      },
    );
  },

  claim(conversationId: string) {
    return apiRequest<Conversation>(`/conversations/${conversationId}/claim`, {
      method: "POST",
    });
  },

  release(conversationId: string) {
    return apiRequest<Conversation>(`/conversations/${conversationId}/release`, {
      method: "POST",
    });
  },

  resumeAi(conversationId: string) {
    return apiRequest<Conversation>(`/conversations/${conversationId}/resume-ai`, {
      method: "POST",
    });
  },

  close(conversationId: string) {
    return apiRequest<Conversation>(`/conversations/${conversationId}/close`, {
      method: "POST",
    });
  },

  reopen(conversationId: string) {
    return apiRequest<Conversation>(`/conversations/${conversationId}/reopen`, {
      method: "POST",
    });
  },

  resetMemory(conversationId: string) {
    return apiRequest<Conversation>(
      `/conversations/${conversationId}/reset-memory`,
      { method: "POST" },
    );
  },
};

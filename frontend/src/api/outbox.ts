import { apiRequest } from "./client";
import type {
  ConversationJob,
  ConversationJobStatus,
  OutboxDeliveryPreview,
  OutboxSummary,
} from "./types";

export const outboxApi = {
  summary() {
    return apiRequest<OutboxSummary>("/conversations/outbox/summary");
  },

  listDeliveries(
    status: ConversationJobStatus | "" = "",
    options: { limit?: number; offset?: number; search?: string } = {},
  ) {
    const query = new URLSearchParams({
      limit: String(options.limit ?? 20),
      offset: String(options.offset ?? 0),
    });
    if (status) query.set("job_status", status);
    if (options.search?.trim()) query.set("search", options.search.trim());
    return apiRequest<OutboxDeliveryPreview[]>(
      `/conversations/outbox/deliveries?${query.toString()}`,
    );
  },

  authorize(jobId: string) {
    return apiRequest<ConversationJob>(
      `/conversations/outbox/jobs/${jobId}/authorize-delivery`,
      {
        method: "POST",
        body: JSON.stringify({ confirm: true }),
      },
    );
  },

  requeue(jobId: string) {
    return apiRequest<ConversationJob>(
      `/conversations/outbox/jobs/${jobId}/requeue`,
      { method: "POST" },
    );
  },
};

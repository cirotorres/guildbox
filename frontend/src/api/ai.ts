import { apiRequest } from "./client";
import type { PlaygroundResponse } from "./types";

export const aiApi = {
  playground(agentId: string, message: string) {
    return apiRequest<PlaygroundResponse>(`/ai/agents/${agentId}/playground`, {
      method: "POST",
      body: JSON.stringify({ message }),
    });
  },
};

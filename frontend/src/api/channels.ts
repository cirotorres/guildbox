import { apiRequest } from "./client";
import type {
  Channel,
  ChannelConnectResult,
  ChannelConnectionHealth,
} from "./types";

export const channelsApi = {
  list() {
    return apiRequest<Channel[]>("/channels");
  },

  get(channelId: string) {
    return apiRequest<Channel>(`/channels/${channelId}`);
  },

  create(name: string) {
    return apiRequest<Channel>("/channels", {
      method: "POST",
      body: JSON.stringify({ type: "instagram", name }),
    });
  },

  update(channelId: string, changes: { name?: string; is_active?: boolean }) {
    return apiRequest<Channel>(`/channels/${channelId}`, {
      method: "PATCH",
      body: JSON.stringify(changes),
    });
  },

  startConnection(channelId: string) {
    return apiRequest<ChannelConnectResult>(`/channels/${channelId}/connection`, {
      method: "POST",
    });
  },

  refreshHealth(channelId: string) {
    return apiRequest<ChannelConnectionHealth>(
      `/channels/${channelId}/connection/health`,
      { method: "POST" },
    );
  },

  disconnect(channelId: string) {
    return apiRequest<Channel>(`/channels/${channelId}/connection/disconnect`, {
      method: "POST",
      body: JSON.stringify({ confirmation: "DESCONECTAR" }),
    });
  },

  remove(channelId: string) {
    return apiRequest<void>(`/channels/${channelId}`, { method: "DELETE" });
  },
};

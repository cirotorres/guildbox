import { apiRequest } from "./client";
import type {
  Agent,
  Channel,
  Company,
  Conversation,
  OutboxSummary,
} from "./types";

export async function loadDashboard() {
  const [company, channels, agents, conversations, outbox] = await Promise.all([
    apiRequest<Company>("/companies/me"),
    apiRequest<Channel[]>("/channels"),
    apiRequest<Agent[]>("/agents"),
    apiRequest<Conversation[]>("/conversations"),
    apiRequest<OutboxSummary>("/conversations/outbox/summary"),
  ]);
  return { company, channels, agents, conversations, outbox };
}

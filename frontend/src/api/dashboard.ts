import { apiRequest } from "./client";
import type {
  Agent,
  Channel,
  Company,
  Conversation,
  OutboxSummary,
  Readiness,
} from "./types";

export async function loadDashboard() {
  const [company, channels, agents, conversations, outbox, readiness] = await Promise.all([
    apiRequest<Company>("/companies/me"),
    apiRequest<Channel[]>("/channels"),
    apiRequest<Agent[]>("/agents"),
    apiRequest<Conversation[]>("/conversations"),
    apiRequest<OutboxSummary>("/conversations/outbox/summary"),
    apiRequest<Readiness>("/companies/me/readiness"),
  ]);
  return { company, channels, agents, conversations, outbox, readiness };
}

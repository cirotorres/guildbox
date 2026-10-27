import type {
  Agent,
  AgentConfiguration,
  AgentCreatePayload,
  AgentUpdatePayload,
  CompanyProfileField,
  EmojiUsage,
  KnowledgeOnboardingAnswers,
  OutsideHoursBehavior,
  Weekday,
  WeeklySchedule,
} from "../../api/types";
import { linesToList, textOrNull } from "../company/profileFields";

export type ScheduleMode = "always" | "custom";

export interface AgentDraft {
  channelId: string;
  name: string;
  avatarId: string;
  objective: string;
  personality: string;
  communicationTone: string;
  behaviorRulesText: string;
  timezone: string;
  scheduleMode: ScheduleMode;
  weeklySchedule: WeeklySchedule;
  outsideHoursBehavior: OutsideHoursBehavior;
  outsideHoursMessage: string;
  appointmentsEnabled: boolean;
  emojiUsage: EmojiUsage;
  disclosure: string;
  handoffRulesText: string;
  forbiddenTopicsText: string;
  neverPromiseText: string;
  profileExtraContext: string;
  profileExcludedFields: CompanyProfileField[];
}

export const emojiUsageOptions: Array<{ value: EmojiUsage; label: string }> = [
  { value: "none", label: "Não usar emojis" },
  { value: "few", label: "Usar poucos emojis" },
  { value: "moderate", label: "Uso moderado de emojis" },
];

export const weekdays: Array<{ key: Weekday; label: string }> = [
  { key: "monday", label: "Segunda" },
  { key: "tuesday", label: "Terça" },
  { key: "wednesday", label: "Quarta" },
  { key: "thursday", label: "Quinta" },
  { key: "friday", label: "Sexta" },
  { key: "saturday", label: "Sábado" },
  { key: "sunday", label: "Domingo" },
];

function browserTimezone() {
  return Intl.DateTimeFormat().resolvedOptions().timeZone || "UTC";
}

function businessHours(): WeeklySchedule {
  return Object.fromEntries(
    weekdays.map(({ key }, index) => [
      key,
      index < 5 ? [{ start: "08:00", end: "18:00" }] : [],
    ]),
  );
}

export function emptyAgentDraft(channelId = ""): AgentDraft {
  return {
    channelId,
    name: "",
    avatarId: "icon-f-1",
    objective: "",
    personality: "",
    communicationTone: "Profissional e acolhedor",
    behaviorRulesText: "",
    timezone: browserTimezone(),
    scheduleMode: "custom",
    weeklySchedule: businessHours(),
    outsideHoursBehavior: "ignore_messages",
    outsideHoursMessage: "",
    appointmentsEnabled: false,
    emojiUsage: "few",
    disclosure: "",
    handoffRulesText: "",
    forbiddenTopicsText: "",
    neverPromiseText: "",
    profileExtraContext: "",
    profileExcludedFields: [],
  };
}

function normalizeSchedule(schedule: WeeklySchedule): WeeklySchedule {
  return Object.fromEntries(
    Object.entries(schedule).map(([day, windows]) => [
      day,
      (windows ?? []).map((window) => ({
        start: window.start.slice(0, 5),
        end: window.end.slice(0, 5),
      })),
    ]),
  );
}

export function agentToDraft(agent: Agent): AgentDraft {
  const schedule = normalizeSchedule(agent.weekly_schedule);
  return {
    channelId: agent.channel_id,
    name: agent.name,
    avatarId: agent.avatar_id,
    objective: agent.objective,
    personality: agent.personality,
    communicationTone: agent.communication_tone,
    behaviorRulesText: agent.behavior_rules.join("\n"),
    timezone: agent.timezone,
    scheduleMode: Object.keys(schedule).length === 0 ? "always" : "custom",
    weeklySchedule: schedule,
    outsideHoursBehavior: agent.outside_hours_behavior,
    outsideHoursMessage: agent.outside_hours_message ?? "",
    appointmentsEnabled: agent.appointments_enabled,
    emojiUsage: agent.emoji_usage,
    disclosure: agent.disclosure ?? "",
    handoffRulesText: agent.handoff_rules.join("\n"),
    forbiddenTopicsText: agent.forbidden_topics.join("\n"),
    neverPromiseText: agent.never_promise.join("\n"),
    profileExtraContext: agent.profile_extra_context ?? "",
    profileExcludedFields: [...agent.profile_excluded_fields],
  };
}

export function draftToConfiguration(draft: AgentDraft): AgentConfiguration {
  return {
    name: draft.name.trim(),
    avatar_id: draft.avatarId,
    objective: draft.objective.trim(),
    personality: draft.personality.trim(),
    communication_tone: draft.communicationTone.trim(),
    behavior_rules: linesToList(draft.behaviorRulesText),
    timezone: draft.timezone.trim(),
    weekly_schedule:
      draft.scheduleMode === "always" ? {} : normalizeSchedule(draft.weeklySchedule),
    outside_hours_behavior: draft.outsideHoursBehavior,
    outside_hours_message:
      draft.outsideHoursBehavior === "automatic_reply"
        ? draft.outsideHoursMessage.trim()
        : null,
    appointments_enabled: draft.appointmentsEnabled,
    emoji_usage: draft.emojiUsage,
    disclosure: textOrNull(draft.disclosure),
    handoff_rules: linesToList(draft.handoffRulesText),
    forbidden_topics: linesToList(draft.forbiddenTopicsText),
    never_promise: linesToList(draft.neverPromiseText),
    profile_extra_context: textOrNull(draft.profileExtraContext),
    profile_excluded_fields: [...draft.profileExcludedFields],
  };
}

export function draftToCreatePayload(draft: AgentDraft): AgentCreatePayload {
  return {
    channel_id: draft.channelId,
    ...draftToConfiguration(draft),
  };
}

export function changedConfiguration(
  agent: Agent,
  draft: AgentDraft,
): AgentUpdatePayload {
  const original = draftToConfiguration(agentToDraft(agent));
  const next = draftToConfiguration(draft);
  const changes: AgentUpdatePayload = {};

  if (draft.channelId && draft.channelId !== agent.channel_id) {
    changes.channel_id = draft.channelId;
  }

  for (const key of Object.keys(next) as Array<keyof AgentConfiguration>) {
    if (JSON.stringify(original[key]) !== JSON.stringify(next[key])) {
      Object.assign(changes, { [key]: next[key] });
    }
  }
  return changes;
}

export function validateAgentDraft(draft: AgentDraft): string | null {
  if (
    !draft.channelId ||
    !draft.name.trim() ||
    !draft.objective.trim() ||
    !draft.personality.trim() ||
    !draft.communicationTone.trim() ||
    !draft.timezone.trim()
  ) {
    return "Preencha todos os campos obrigatórios.";
  }
  if (
    draft.outsideHoursBehavior === "automatic_reply" &&
    !draft.outsideHoursMessage.trim()
  ) {
    return "Informe a mensagem automática enviada fora do horário.";
  }
  if (draft.scheduleMode === "custom") {
    for (const windows of Object.values(draft.weeklySchedule)) {
      for (const window of windows ?? []) {
        if (!window.start || !window.end || window.start >= window.end) {
          return "Revise os intervalos da agenda: o início deve ser anterior ao fim.";
        }
      }
    }
  }
  return null;
}

// Campo do Agent (target do template) → campo de texto do formulário.
export const BEHAVIOR_DRAFT_FIELDS = {
  communication_tone: "communicationTone",
  emoji_usage: "emojiUsage",
  disclosure: "disclosure",
  handoff_rules: "handoffRulesText",
  forbidden_topics: "forbiddenTopicsText",
  never_promise: "neverPromiseText",
} as const satisfies Record<string, keyof AgentDraft>;

export type BehaviorField = keyof typeof BEHAVIOR_DRAFT_FIELDS;

export function normalizeEmojiUsage(value: string): EmojiUsage | null {
  const lowered = value.trim().toLowerCase();
  if (lowered === "none" || lowered === "few" || lowered === "moderate") return lowered;
  if (lowered.includes("não usar") || lowered.includes("nao usar")) return "none";
  if (lowered.includes("pouc")) return "few";
  if (lowered.includes("moderad")) return "moderate";
  return null;
}

/** Pré-preenche o comportamento com as respostas `agent.*` de um onboarding publicado. */
export function applyOnboardingBehavior(
  draft: AgentDraft,
  answers: KnowledgeOnboardingAnswers,
): AgentDraft {
  const next = { ...draft };
  for (const [field, draftKey] of Object.entries(BEHAVIOR_DRAFT_FIELDS)) {
    const raw = answers[`agent.${field === "communication_tone" ? "tone" : field}`];
    if (raw === undefined || raw === null) continue;
    const text = Array.isArray(raw) ? raw.map(String).join("\n") : String(raw).trim();
    if (!text) continue;
    if (draftKey === "emojiUsage") {
      const usage = normalizeEmojiUsage(text);
      if (usage) next.emojiUsage = usage;
    } else {
      next[draftKey] = text;
    }
  }
  return next;
}


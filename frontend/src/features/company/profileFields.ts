import type { CompanyProfileField, CompanyProfileFields } from "../../api/types";

export interface ProfileFieldDefinition {
  key: CompanyProfileField;
  label: string;
  kind: "text" | "longText" | "list";
  maxLength?: number;
  maxItems?: number;
}

// Mesma ordem e limites de `companies/profile.py` e `CompanyProfileUpdate`.
export const PROFILE_FIELD_DEFINITIONS: ProfileFieldDefinition[] = [
  { key: "public_name", label: "Nome", kind: "text", maxLength: 120 },
  { key: "segment", label: "Segmento", kind: "text", maxLength: 120 },
  { key: "short_description", label: "Descrição", kind: "longText", maxLength: 800 },
  { key: "main_offers", label: "Principais ofertas", kind: "list", maxItems: 20 },
  { key: "differentiators", label: "Diferenciais", kind: "list", maxItems: 20 },
  { key: "not_served", label: "Não atendemos", kind: "list", maxItems: 30 },
  { key: "address", label: "Endereço", kind: "longText", maxLength: 600 },
  { key: "reference_point", label: "Ponto de referência", kind: "text", maxLength: 200 },
  { key: "service_hours", label: "Horário de atendimento", kind: "longText", maxLength: 600 },
  { key: "holidays", label: "Feriados", kind: "longText", maxLength: 600 },
  { key: "payment_methods", label: "Formas de pagamento", kind: "list", maxItems: 20 },
  {
    key: "parking_or_access",
    label: "Estacionamento ou acesso",
    kind: "longText",
    maxLength: 800,
  },
  { key: "official_contacts", label: "Contatos oficiais", kind: "list", maxItems: 20 },
];

export const PROFILE_FIELD_LABELS = Object.fromEntries(
  PROFILE_FIELD_DEFINITIONS.map((field) => [field.key, field.label]),
) as Record<CompanyProfileField, string>;

export type ProfileDraft = Record<CompanyProfileField, string>;

export function linesToList(value: string): string[] {
  return value
    .split("\n")
    .map((item) => item.trim())
    .filter(Boolean);
}

export function textOrNull(value: string): string | null {
  const trimmed = value.trim();
  return trimmed ? trimmed : null;
}

export function profileToDraft(profile: CompanyProfileFields): ProfileDraft {
  return Object.fromEntries(
    PROFILE_FIELD_DEFINITIONS.map(({ key, kind }) => {
      const value = profile[key];
      return [key, kind === "list" ? (value as string[]).join("\n") : ((value as string) ?? "")];
    }),
  ) as ProfileDraft;
}

export function draftToProfile(draft: ProfileDraft): CompanyProfileFields {
  return Object.fromEntries(
    PROFILE_FIELD_DEFINITIONS.map(({ key, kind }) => [
      key,
      kind === "list" ? linesToList(draft[key]) : textOrNull(draft[key]),
    ]),
  ) as unknown as CompanyProfileFields;
}

export type UserRole = "owner" | "operator";

export interface User {
  id: string;
  company_id: string;
  name: string;
  email: string;
  role: UserRole;
  created_at: string;
}

export interface Company {
  id: string;
  name: string;
  plan: string;
  created_at: string;
}

export type ReadinessStepStatus = "done" | "pending" | "attention";

export interface ReadinessStep {
  code: string;
  status: ReadinessStepStatus;
  title: string;
  detail: string;
  href: string | null;
}

export interface Readiness {
  score: number;
  level: "incomplete" | "testable" | "assisted" | "ready";
  steps: ReadinessStep[];
  next_step_code: string | null;
}

export interface CompanyProfileFields {
  public_name: string | null;
  segment: string | null;
  short_description: string | null;
  main_offers: string[];
  differentiators: string[];
  not_served: string[];
  address: string | null;
  reference_point: string | null;
  service_hours: string | null;
  holidays: string | null;
  payment_methods: string[];
  parking_or_access: string | null;
  official_contacts: string[];
}

export type CompanyProfileField = keyof CompanyProfileFields;

export interface CompanyProfile extends CompanyProfileFields {
  company_id: string;
  content_version: number;
  completion: number;
  updated_at: string;
}

export interface Channel {
  id: string;
  company_id: string;
  type: string;
  name: string;
  external_username: string | null;
  connection_status:
    | "not_connected"
    | "pending"
    | "connected"
    | "needs_reconnect"
    | "disconnected";
  connection_updated_at: string | null;
  health_status: "unknown" | "healthy" | "warning" | "error";
  health_checked_at: string | null;
  can_post: boolean | null;
  can_fetch_analytics: boolean | null;
  is_linked: boolean;
  is_active: boolean;
  created_at: string;
}

export interface ChannelConnectResult {
  authorization_url: string;
  connection_status: Channel["connection_status"];
}

export interface ChannelConnectionHealth {
  connection_status: Channel["connection_status"];
  health_status: Channel["health_status"];
  checked_at: string;
  needs_reconnect: boolean;
  can_post: boolean | null;
  can_fetch_analytics: boolean | null;
}

export interface Agent {
  id: string;
  company_id: string;
  channel_id: string;
  name: string;
  avatar_id: string;
  objective: string;
  personality: string;
  communication_tone: string;
  behavior_rules: string[];
  timezone: string;
  weekly_schedule: WeeklySchedule;
  outside_hours_behavior: OutsideHoursBehavior;
  outside_hours_message: string | null;
  appointments_enabled: boolean;
  emoji_usage: EmojiUsage;
  disclosure: string | null;
  handoff_rules: string[];
  forbidden_topics: string[];
  never_promise: string[];
  profile_extra_context: string | null;
  profile_excluded_fields: CompanyProfileField[];
  config_version: number;
  status: "active" | "paused";
  created_at: string;
  updated_at: string;
}

export type Weekday =
  | "monday"
  | "tuesday"
  | "wednesday"
  | "thursday"
  | "friday"
  | "saturday"
  | "sunday";

export interface TimeWindow {
  start: string;
  end: string;
}

export type WeeklySchedule = Partial<Record<Weekday, TimeWindow[]>>;

export type EmojiUsage = "none" | "few" | "moderate";

export type OutsideHoursBehavior =
  | "pause_automatically"
  | "ignore_messages"
  | "automatic_reply";

export interface AgentConfiguration {
  channel_id?: string;
  name: string;
  avatar_id: string;
  objective: string;
  personality: string;
  communication_tone: string;
  behavior_rules: string[];
  timezone: string;
  weekly_schedule: WeeklySchedule;
  outside_hours_behavior: OutsideHoursBehavior;
  outside_hours_message: string | null;
  appointments_enabled: boolean;
  emoji_usage: EmojiUsage;
  disclosure: string | null;
  handoff_rules: string[];
  forbidden_topics: string[];
  never_promise: string[];
  profile_extra_context: string | null;
  profile_excluded_fields: CompanyProfileField[];
}

export interface AgentCreatePayload extends AgentConfiguration {
  channel_id: string;
  // Nulo/omitido: o backend associa a Base principal.
  knowledge_base_ids?: string[];
  apply_onboarding_run_id?: string;
}

export type AgentUpdatePayload = Partial<AgentConfiguration> & {
  apply_onboarding_run_id?: string;
};

export interface AgentSuggestions {
  available: boolean;
  objective: string | null;
  personality: string | null;
  disclosure: string | null;
  name_examples: string[];
}

export type ConversationStatus =
  | "open"
  | "waiting_human"
  | "human_active"
  | "closed";

export interface Customer {
  id: string;
  company_id: string;
  display_name: string | null;
  last_seen_at: string | null;
  created_at: string;
  updated_at: string;
}

export interface Conversation {
  id: string;
  company_id: string;
  customer_id: string;
  channel_id: string | null;
  agent_id: string | null;
  assigned_user_id: string | null;
  channel_type_snapshot: string;
  channel_name_snapshot: string;
  agent_name_snapshot: string;
  assigned_user_name_snapshot: string | null;
  status: ConversationStatus;
  handoff_reason: string | null;
  opened_at: string;
  last_message_at: string;
  closed_at: string | null;
  memory_reset_at: string | null;
  created_at: string;
  updated_at: string;
}

export type MessageDirection = "inbound" | "outbound" | "internal";
export type MessageSenderType = "customer" | "agent" | "user" | "system";
export type MessageDeliveryStatus =
  | "received"
  | "pending"
  | "sent"
  | "delivered"
  | "read"
  | "failed"
  | "not_applicable";

export interface ConversationMessage {
  id: string;
  conversation_id: string;
  author_user_id: string | null;
  client_request_id: string | null;
  in_reply_to_message_id: string | null;
  direction: MessageDirection;
  sender_type: MessageSenderType;
  author_name_snapshot: string | null;
  content: string;
  content_type: string;
  delivery_status: MessageDeliveryStatus;
  needs_human: boolean;
  warning_codes: string[];
  ai_sources: Array<Record<string, unknown>> | null;
  automation_action: string | null;
  automation_completed_at: string | null;
  occurred_at: string;
  created_at: string;
}

export type ConversationJobStatus =
  | "pending"
  | "processing"
  | "completed"
  | "dead_letter";

export interface ConversationJob {
  id: string;
  job_type: "process_inbound" | "deliver_outbound";
  status: ConversationJobStatus;
  inbound_message_id: string | null;
  outbound_message_id: string | null;
  attempts: number;
  max_attempts: number;
  available_at: string;
  leased_until: string | null;
  completed_at: string | null;
  last_error_code: string | null;
  requeue_count: number;
  last_requeued_at: string | null;
  last_requeued_by_user_id: string | null;
  delivery_authorized_at: string | null;
  delivery_authorized_by_user_id: string | null;
  created_at: string;
  updated_at: string;
}

export interface HumanReplyResult {
  message: ConversationMessage;
  job: ConversationJob;
  created: boolean;
}

export interface OutboxDeliveryPreview {
  job_id: string;
  conversation_id: string;
  status: ConversationJobStatus;
  attempts: number;
  max_attempts: number;
  available_at: string;
  completed_at: string | null;
  last_error_code: string | null;
  requeue_count: number;
  delivery_authorized_at: string | null;
  message_content: string;
  message_delivery_status: MessageDeliveryStatus;
  sender_type: MessageSenderType;
  author_name: string | null;
  customer_display_name: string | null;
  channel_name: string;
  created_at: string;
}

export interface OutboxSummary {
  delivery_mode: "disabled" | "simulated" | "zernio_manual" | "zernio_auto";
  pending: number;
  processing: number;
  completed: number;
  dead_letter: number;
  due: number;
  oldest_pending_at: string | null;
}

export interface SchedulableService {
  id: string;
  knowledge_base_id: string;
  name: string;
  description: string | null;
  price_mode: "fixed" | "starting_at" | "on_request";
  price_amount: string | null;
  currency: string;
  duration_minutes: number;
}

export interface ProfessionalService {
  service_id: string;
  service_name: string;
  duration_minutes: number;
  duration_override_minutes: number | null;
}

export interface AvailabilityRule {
  id: string;
  weekday: number;
  start_time: string;
  end_time: string;
  effective_from: string | null;
  effective_until: string | null;
  active: boolean;
}

export interface SchedulingProfessional {
  id: string;
  company_id: string;
  name: string;
  timezone: string;
  active: boolean;
  services: ProfessionalService[];
  availability_rules: AvailabilityRule[];
  created_at: string;
  updated_at: string;
}

export interface AvailabilityBlock {
  id: string;
  professional_id: string;
  starts_at: string;
  ends_at: string;
  reason: string | null;
  created_at: string;
}

export interface AvailableSlot {
  professional_id: string;
  professional_name: string;
  starts_at: string;
  ends_at: string;
  timezone: string;
  duration_minutes: number;
}

export type AppointmentStatus =
  | "confirmed"
  | "cancelled"
  | "completed"
  | "no_show";

export interface AppointmentItem {
  id: string;
  service_id: string | null;
  service_name: string;
  quantity: number;
  duration_minutes: number;
  unit_price: string | null;
  currency: string;
}

export interface Appointment {
  id: string;
  professional_id: string;
  customer_id: string | null;
  conversation_id: string | null;
  starts_at: string;
  ends_at: string;
  timezone: string;
  status: AppointmentStatus;
  source: "agent" | "manual";
  customer_name: string;
  customer_contact: string | null;
  channel_type: string | null;
  channel_name: string | null;
  channel_label: string | null;
  professional_name: string;
  notes: string | null;
  items: AppointmentItem[];
  confirmed_at: string;
  cancelled_at: string | null;
  cancelled_by_user_id: string | null;
  cancellation_reason: string | null;
  created_at: string;
}

export interface TokenResponse {
  access_token: string;
  token_type: string;
}

export interface SignupResponse extends TokenResponse {
  company: Company;
  user: User;
}

export interface AcceptInvitationResponse extends TokenResponse {
  user: User;
}

export interface InvitationInfo {
  email: string;
  company_name: string;
}

export interface DetailResponse {
  detail: string;
}

export type InvitationStatus = "pending" | "accepted" | "revoked";

export interface Invitation {
  id: string;
  email: string;
  status: InvitationStatus;
  expires_at: string;
  created_at: string;
}

export interface KnowledgeBase {
  id: string;
  company_id: string;
  name: string;
  description: string | null;
  content_version: number;
  structured_index_status: "pending" | "queued" | "indexing" | "ready" | "failed";
  structured_index_version: number | null;
  structured_indexed_at: string | null;
  structured_index_error?: string | null;
  status: "active" | "archived";
  is_primary: boolean;
  created_at: string;
  updated_at: string;
}

export interface KnowledgeStructuredIndexResult {
  indexed: number;
  deleted: number;
  skipped: number;
}

export type KnowledgeStatus = "active" | "archived";
export type PriceMode = "fixed" | "starting_at" | "on_request";
export type AvailabilityStatus = "available" | "unavailable" | "on_request";

export type PolicyCategory =
  | "cancellation"
  | "rescheduling"
  | "exchange_return"
  | "warranty"
  | "delay"
  | "payment"
  | "other";

export interface Policy {
  id: string;
  company_id: string;
  knowledge_base_id: string;
  title: string;
  content: string;
  category: PolicyCategory;
  priority: number;
  status: KnowledgeStatus;
  created_at: string;
  updated_at: string;
}

export interface PolicyPayload {
  title: string;
  content: string;
  category: PolicyCategory;
  priority: number;
}

export interface FAQ {
  id: string;
  company_id: string;
  knowledge_base_id: string;
  question: string;
  answer: string;
  status: KnowledgeStatus;
  created_at: string;
  updated_at: string;
}

export interface CatalogItem {
  id: string;
  company_id: string;
  knowledge_base_id: string;
  name: string;
  description: string | null;
  category: string | null;
  price_mode: PriceMode;
  price_amount: string | null;
  currency: string;
  availability: AvailabilityStatus;
  notes: string | null;
  status: KnowledgeStatus;
  created_at: string;
  updated_at: string;
}

export interface Product extends CatalogItem {
  sku: string | null;
  unit: string | null;
}

export interface Service extends CatalogItem {
  duration_minutes: number | null;
  requires_scheduling: boolean;
}

export interface CatalogPayload {
  name: string;
  description: string | null;
  category: string | null;
  price_mode: PriceMode;
  price_amount: string | null;
  currency: string;
  availability: AvailabilityStatus;
  notes: string | null;
}

export interface ProductPayload extends CatalogPayload {
  sku: string | null;
  unit: string | null;
}

export interface ServicePayload extends CatalogPayload {
  duration_minutes: number | null;
  requires_scheduling: boolean;
}

export interface KnowledgeOnboardingQuestionOption {
  value: string;
  label: string;
}

export interface KnowledgeOnboardingQuestionDefinition {
  code: string;
  label: string;
  help_text: string | null;
  type: string;
  required: boolean;
  max_length: number | null;
  max_items: number | null;
  placeholder: string | null;
  options: KnowledgeOnboardingQuestionOption[];
  destinations: string[];
  target: KnowledgeOnboardingTarget | null;
}

export interface KnowledgeOnboardingTarget {
  type: "company_profile" | "agent" | "knowledge" | "catalog";
  field: string | null;
  kind: string | null;
  category: string | null;
}

export interface KnowledgeOnboardingSectionDefinition {
  code: string;
  title: string;
  description: string | null;
  scope: "company" | "agent";
  questions: KnowledgeOnboardingQuestionDefinition[];
}

export interface KnowledgeOnboardingTemplateDefinition {
  code: string;
  version: number;
  title: string;
  description: string | null;
  sections: KnowledgeOnboardingSectionDefinition[];
}

export type KnowledgeOnboardingRunStatus =
  | "draft"
  | "ready_to_publish"
  | "published"
  | "archived";

export type KnowledgeOnboardingAnswers = Record<string, unknown>;

export interface KnowledgeOnboardingPreviewPolicy {
  source_code: string;
  title: string;
  content: string;
  category: PolicyCategory;
}

export interface KnowledgeOnboardingPreviewFAQ {
  source_code: string;
  question: string;
  answer: string;
}

export interface KnowledgeOnboardingPreviewCatalogItem {
  source_code: string;
  kind: "product" | "service";
  name: string;
  description: string | null;
  category: string | null;
  price_mode: PriceMode;
  price_amount: string | null;
  currency: string;
  availability: AvailabilityStatus;
  notes: string | null;
  sku: string | null;
  unit: string | null;
  duration_minutes: number | null;
  requires_scheduling: boolean;
}

export interface KnowledgeOnboardingPreview {
  template_code: string;
  template_version: number;
  completion_score: number;
  company_profile: Partial<CompanyProfileFields>;
  policies: KnowledgeOnboardingPreviewPolicy[];
  faqs: KnowledgeOnboardingPreviewFAQ[];
  products: KnowledgeOnboardingPreviewCatalogItem[];
  services: KnowledgeOnboardingPreviewCatalogItem[];
  agent_behavior: Record<string, unknown>;
  skipped: string[];
}

export interface KnowledgeOnboardingRun {
  id: string;
  company_id: string;
  knowledge_base_id: string | null;
  published_base_id: string | null;
  template_code: string;
  template_version: number;
  status: KnowledgeOnboardingRunStatus;
  answers: KnowledgeOnboardingAnswers;
  generated_preview: KnowledgeOnboardingPreview | null;
  completion_score: number;
  published_at: string | null;
  agent_behavior_applied_at?: string | null;
  agent_behavior_pending: boolean;
  created_at: string;
  updated_at: string;
}

export interface KnowledgeOnboardingPublishResult {
  run: KnowledgeOnboardingRun;
  created: number;
  updated: number;
  skipped: number;
  target_ids: string[];
  agent_behavior_pending: boolean;
}

export type DocumentStatus =
  | "uploaded"
  | "queued"
  | "processing"
  | "ready"
  | "failed"
  | "archived";

export type DocumentIndexStatus =
  | "pending"
  | "queued"
  | "indexing"
  | "ready"
  | "failed";

export interface KnowledgeDocument {
  id: string;
  company_id: string;
  knowledge_base_id: string;
  uploaded_by_user_id: string | null;
  original_filename: string;
  file_extension: string;
  content_type: string;
  size_bytes: number;
  checksum_sha256: string;
  status: DocumentStatus;
  error_message: string | null;
  archived_at: string | null;
  processing_attempts: number;
  queued_at: string | null;
  processing_started_at: string | null;
  processed_at: string | null;
  index_status: DocumentIndexStatus;
  index_attempts: number;
  index_error_message: string | null;
  indexed_at: string | null;
  created_at: string;
  updated_at: string;
}

export interface DocumentPreviewRow {
  sheet_name?: string;
  row_number?: number;
  data: Record<string, unknown>;
}

export interface DocumentPreview {
  document_id: string;
  status: DocumentStatus;
  row_count: number;
  column_count: number;
  sheet_count: number;
  schema_summary: Record<string, unknown>;
  rows: DocumentPreviewRow[];
  parser_version: number;
  processed_at: string;
}

export type AgentChangeRequestStatus = "pending" | "approved" | "rejected";

export interface AgentChangeRequest {
  id: string;
  company_id: string;
  agent_id: string;
  requested_by_user_id: string | null;
  requested_by_name: string;
  proposed_changes: AgentUpdatePayload & { knowledge_base_ids?: string[] };
  base_config_version: number;
  status: AgentChangeRequestStatus;
  reviewed_by_user_id: string | null;
  reviewed_by_name: string | null;
  review_note: string | null;
  reviewed_at: string | null;
  created_at: string;
  updated_at: string;
}

export type PlaygroundSourceKind =
  | "company_rule"
  | "product"
  | "service"
  | "faq"
  | "document";

export interface PlaygroundSource {
  kind: PlaygroundSourceKind;
  source_id: string;
  knowledge_base_id: string;
  knowledge_base_name: string;
  title: string;
  excerpt: string;
  score: number | null;
  document_id: string | null;
  original_filename: string | null;
  sheet_name: string | null;
  source_row_start: number | null;
  source_row_end: number | null;
}

export interface PlaygroundResponse {
  answer: string;
  needs_human: boolean;
  sources: PlaygroundSource[];
  warnings: string[];
  persisted: false;
  channel_message_sent: false;
}

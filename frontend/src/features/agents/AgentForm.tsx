import { Sparkles } from "lucide-react";
import type { ReactNode } from "react";
import { Link } from "react-router-dom";

import type {
  AgentSuggestions,
  Channel,
  CompanyProfileField,
  KnowledgeOnboardingSectionDefinition,
} from "../../api/types";
import { Alert } from "../../components/Feedback";
import { FormField } from "../../components/FormField";
import { PROFILE_FIELD_DEFINITIONS } from "../company/profileFields";
import { AgentBehaviorStep } from "./AgentBehaviorStep";
import { AgentAvatar, agentAvatarOptions } from "./agentAvatars";
import { type AgentDraft, emojiUsageOptions } from "./agentForm";
import { ScheduleEditor } from "./ScheduleEditor";

export type AgentFormStep = 1 | 2 | 3;

const stepTitles: Record<AgentFormStep, string> = {
  1: "Identidade",
  2: "Comportamento",
  3: "Conhecimento e agenda",
};

const toneOptions = [
  "Profissional e acolhedor",
  "Direto e objetivo",
  "Consultivo",
  "Informal e amigável",
  "Premium e discreto",
];

function SuggestionButton({
  value,
  disabled,
  onUse,
}: {
  value?: string | null;
  disabled: boolean;
  onUse: (value: string) => void;
}) {
  if (!value) return null;
  return (
    <button
      className="button button--ghost"
      disabled={disabled}
      type="button"
      onClick={() => onUse(value)}
    >
      <Sparkles size={14} /> Usar sugestão
    </button>
  );
}

export function AgentForm({
  draft,
  channels,
  showChannel = false,
  disabled = false,
  step,
  onStepChange,
  behaviorSection,
  suggestions,
  prefilledFromOnboarding = false,
  knowledgeSection,
  onChange,
}: {
  draft: AgentDraft;
  channels?: Channel[];
  showChannel?: boolean;
  disabled?: boolean;
  step: AgentFormStep;
  onStepChange: (step: AgentFormStep) => void;
  behaviorSection?: KnowledgeOnboardingSectionDefinition | null;
  suggestions?: AgentSuggestions | null;
  prefilledFromOnboarding?: boolean;
  knowledgeSection?: ReactNode;
  onChange: (draft: AgentDraft) => void;
}) {
  function change<K extends keyof AgentDraft>(key: K, value: AgentDraft[K]) {
    onChange({ ...draft, [key]: value });
  }

  function toggleExcludedField(field: CompanyProfileField, excluded: boolean) {
    const others = draft.profileExcludedFields.filter((item) => item !== field);
    change("profileExcludedFields", excluded ? [...others, field] : others);
  }

  // Tons vindos do onboarding ou da migração podem não estar na lista sugerida.
  const tones =
    toneOptions.includes(draft.communicationTone) || !draft.communicationTone
      ? toneOptions
      : [draft.communicationTone, ...toneOptions];
  const ready = suggestions?.available ? suggestions : null;

  return (
    <div className="agent-form">
      <nav className="onboarding-steps" aria-label="Etapas do funcionário">
        <ol>
          {([1, 2, 3] as AgentFormStep[]).map((item) => (
            <li key={item} aria-current={item === step ? "step" : undefined}>
              <button
                className={item === step ? "onboarding-steps__current" : undefined}
                type="button"
                onClick={() => onStepChange(item)}
              >
                {item}. {stepTitles[item]}
              </button>
            </li>
          ))}
        </ol>
      </nav>

      {step === 1 && (
        <section className="form-section">
          <div className="form-section__heading">
            <span>1</span>
            <div>
              <h2>Identidade e função</h2>
              <p>Defina quem este funcionário é e qual resultado deve buscar.</p>
            </div>
          </div>
          {suggestions && !suggestions.available && (
            <Alert tone="info">
              Conte sobre a empresa primeiro para receber sugestões.{" "}
              <Link to="/app/conhecimento/onboarding">Contar sobre a empresa</Link>
            </Alert>
          )}
          <div className="form-grid">
            <fieldset className="avatar-picker form-field--wide" disabled={disabled}>
              <legend>Avatar do funcionário</legend>
              <p>Escolha a imagem que representa este Funcionário Virtual na área interna.</p>
              <div className="avatar-picker__grid">
                {agentAvatarOptions.map((avatar) => (
                  <label
                    className={`avatar-picker__option${
                      draft.avatarId === avatar.id ? " avatar-picker__option--selected" : ""
                    }`}
                    key={avatar.id}
                  >
                    <input
                      type="radio"
                      name="agent_avatar"
                      value={avatar.id}
                      checked={draft.avatarId === avatar.id}
                      disabled={disabled}
                      onChange={() => change("avatarId", avatar.id)}
                    />
                    <AgentAvatar
                      avatarId={avatar.id}
                      className="avatar-picker__preview"
                      name={avatar.label}
                    />
                    <span>{avatar.label.replace("Avatar ", "")}</span>
                  </label>
                ))}
              </div>
            </fieldset>
            {showChannel && (
              <label className="form-field">
                <span>Canal</span>
                <select
                  value={draft.channelId}
                  disabled={disabled}
                  onChange={(event) => change("channelId", event.target.value)}
                  required
                >
                  <option value="">Selecione um canal</option>
                  {channels?.map((channel) => (
                    <option key={channel.id} value={channel.id}>
                      {channel.name}
                    </option>
                  ))}
                </select>
                <small>
                  Apenas um Funcionário Virtual pode ficar ativo por canal ao mesmo tempo.
                </small>
              </label>
            )}
            <div className="form-field">
              <FormField
                label="Nome do Funcionário Virtual"
                name="agent_name"
                maxLength={255}
                value={draft.name}
                disabled={disabled}
                onChange={(event) => change("name", event.target.value)}
                required
              />
              {ready && ready.name_examples.length > 0 && (
                <div className="suggestion-chips">
                  {ready.name_examples.map((name) => (
                    <button
                      className="button button--ghost"
                      disabled={disabled}
                      key={name}
                      type="button"
                      onClick={() => change("name", name)}
                    >
                      {name}
                    </button>
                  ))}
                </div>
              )}
            </div>
            <label className="form-field form-field--wide">
              <span>Objetivo</span>
              <textarea
                maxLength={1000}
                rows={4}
                value={draft.objective}
                disabled={disabled}
                placeholder="Ex.: Recepcionar clientes, esclarecer dúvidas e identificar quando transferir para uma pessoa."
                onChange={(event) => change("objective", event.target.value)}
                required
              />
              <small>
                Seja específico e curto. Ex.: recepcionar, tirar dúvidas, qualificar e
                encaminhar quando faltar informação.
              </small>
            </label>
            <SuggestionButton
              value={ready?.objective}
              disabled={disabled}
              onUse={(value) => change("objective", value)}
            />
            <label className="form-field form-field--wide">
              <span>Personalidade</span>
              <textarea
                maxLength={800}
                rows={3}
                value={draft.personality}
                disabled={disabled}
                placeholder="Ex.: Atenciosa, objetiva, paciente e cordial."
                onChange={(event) => change("personality", event.target.value)}
                required
              />
              <small>Descreva o estilo, não regras operacionais.</small>
            </label>
            <SuggestionButton
              value={ready?.personality}
              disabled={disabled}
              onUse={(value) => change("personality", value)}
            />
          </div>
        </section>
      )}

      {step === 2 && (
        <section className="form-section">
          <div className="form-section__heading">
            <span>2</span>
            <div>
              <h2>Comportamento</h2>
              <p>Tom, limites e quando chamar uma pessoa. Valem só para este funcionário.</p>
            </div>
          </div>
          {prefilledFromOnboarding && (
            <Alert tone="info">Preenchido a partir do onboarding da empresa.</Alert>
          )}
          {behaviorSection ? (
            <AgentBehaviorStep
              section={behaviorSection}
              draft={draft}
              disabled={disabled}
              suggestedDisclosure={ready?.disclosure}
              onChange={onChange}
            />
          ) : (
            <div className="form-grid">
              <label className="form-field">
                <span>Tom de comunicação</span>
                <select
                  value={draft.communicationTone}
                  disabled={disabled}
                  onChange={(event) => change("communicationTone", event.target.value)}
                  required
                >
                  {tones.map((tone) => (
                    <option key={tone} value={tone}>
                      {tone}
                    </option>
                  ))}
                </select>
              </label>
              <label className="form-field">
                <span>Uso de emojis</span>
                <select
                  value={draft.emojiUsage}
                  disabled={disabled}
                  onChange={(event) =>
                    change("emojiUsage", event.target.value as AgentDraft["emojiUsage"])
                  }
                >
                  {emojiUsageOptions.map((option) => (
                    <option key={option.value} value={option.value}>
                      {option.label}
                    </option>
                  ))}
                </select>
              </label>
              <label className="form-field form-field--wide">
                <span>Como se identificar</span>
                <textarea
                  maxLength={600}
                  rows={2}
                  value={draft.disclosure}
                  disabled={disabled}
                  onChange={(event) => change("disclosure", event.target.value)}
                />
              </label>
              <label className="form-field form-field--wide">
                <span>Quando chamar um atendente humano</span>
                <textarea
                  rows={3}
                  value={draft.handoffRulesText}
                  disabled={disabled}
                  onChange={(event) => change("handoffRulesText", event.target.value)}
                />
                <small>Uma por linha, até 30 itens.</small>
              </label>
              <label className="form-field form-field--wide">
                <span>Assuntos que não deve responder</span>
                <textarea
                  rows={3}
                  value={draft.forbiddenTopicsText}
                  disabled={disabled}
                  onChange={(event) => change("forbiddenTopicsText", event.target.value)}
                />
              </label>
              <label className="form-field form-field--wide">
                <span>Promessas que nunca deve fazer</span>
                <textarea
                  rows={3}
                  value={draft.neverPromiseText}
                  disabled={disabled}
                  onChange={(event) => change("neverPromiseText", event.target.value)}
                />
              </label>
            </div>
          )}
          <label className="form-field form-field--wide">
            <span>Regras de comportamento</span>
            <textarea
              maxLength={2000}
              rows={4}
              value={draft.behaviorRulesText}
              disabled={disabled}
              placeholder={"Uma regra por linha\nNunca inventar informações"}
              onChange={(event) => change("behaviorRulesText", event.target.value)}
            />
            <small>Uma regra por linha, até 50 regras.</small>
          </label>
        </section>
      )}

      {step === 3 && (
        <>
          {knowledgeSection}

          <section className="form-section">
            <div className="form-section__heading">
              <span>3</span>
              <div>
                <h2>Ajustes deste funcionário</h2>
                <p>
                  Refinam o Perfil da Empresa só para este funcionário, sem alterar o Perfil.
                </p>
              </div>
            </div>
            <div className="form-grid">
              <label className="form-field form-field--wide">
                <span>Informação extra que só este funcionário conhece</span>
                <textarea
                  maxLength={1500}
                  rows={3}
                  value={draft.profileExtraContext}
                  disabled={disabled}
                  placeholder="Ex.: Atendo somente a unidade Aldeota."
                  onChange={(event) => change("profileExtraContext", event.target.value)}
                />
              </label>
              <fieldset className="form-field form-field--wide" disabled={disabled}>
                <legend>Campos do Perfil que este funcionário não deve usar</legend>
                {PROFILE_FIELD_DEFINITIONS.map((field) => (
                  <label className="form-field--checkbox" key={field.key}>
                    <input
                      type="checkbox"
                      checked={draft.profileExcludedFields.includes(field.key)}
                      onChange={(event) => toggleExcludedField(field.key, event.target.checked)}
                    />
                    <span>{field.label}</span>
                  </label>
                ))}
              </fieldset>
            </div>
          </section>

          <section className="form-section">
            <div className="form-section__heading">
              <span>3</span>
              <div>
                <h2>Agenda semanal</h2>
                <p>Escolha explicitamente quando a automação deve estar disponível.</p>
              </div>
            </div>
            <FormField
              label="Fuso horário IANA"
              name="timezone"
              list="timezone-suggestions"
              maxLength={64}
              value={draft.timezone}
              disabled={disabled}
              onChange={(event) => change("timezone", event.target.value)}
              required
            />
            <datalist id="timezone-suggestions">
              <option value="America/Fortaleza" />
              <option value="America/Sao_Paulo" />
              <option value="America/Manaus" />
              <option value="America/Recife" />
              <option value="UTC" />
            </datalist>
            <ScheduleEditor draft={draft} disabled={disabled} onChange={onChange} />
            <label className="form-field form-field--wide form-field--checkbox">
              <input
                type="checkbox"
                checked={draft.appointmentsEnabled}
                disabled={disabled}
                onChange={(event) => change("appointmentsEnabled", event.target.checked)}
              />
              <span>
                Habilitar agendamentos por conversa
                <small>
                  Use apenas quando este Funcionário Virtual puder consultar serviços
                  agendáveis, oferecer horários e criar reservas após confirmação.
                </small>
              </span>
            </label>
          </section>

          <section className="form-section">
            <div className="form-section__heading">
              <span>3</span>
              <div>
                <h2>Fora do horário</h2>
                <p>Defina o comportamento quando a agenda estiver fechada.</p>
              </div>
            </div>
            <div className="form-grid">
              <label className="form-field">
                <span>Comportamento</span>
                <select
                  value={draft.outsideHoursBehavior}
                  disabled={disabled}
                  onChange={(event) =>
                    change(
                      "outsideHoursBehavior",
                      event.target.value as AgentDraft["outsideHoursBehavior"],
                    )
                  }
                >
                  <option value="ignore_messages">Ignorar mensagens</option>
                  <option value="pause_automatically">Pausar automaticamente</option>
                  <option value="automatic_reply">Enviar resposta automática</option>
                </select>
              </label>
              {draft.outsideHoursBehavior === "automatic_reply" && (
                <label className="form-field form-field--wide">
                  <span>Mensagem automática</span>
                  <textarea
                    maxLength={2000}
                    rows={3}
                    value={draft.outsideHoursMessage}
                    disabled={disabled}
                    onChange={(event) => change("outsideHoursMessage", event.target.value)}
                    required
                  />
                </label>
              )}
            </div>
          </section>
        </>
      )}

      <div className="agent-form__step-actions">
        {step > 1 && (
          <button
            className="button button--secondary"
            type="button"
            onClick={() => onStepChange((step - 1) as AgentFormStep)}
          >
            Anterior
          </button>
        )}
        {step < 3 && (
          <button
            className="button button--secondary"
            type="button"
            onClick={() => onStepChange((step + 1) as AgentFormStep)}
          >
            Próximo
          </button>
        )}
      </div>
    </div>
  );
}

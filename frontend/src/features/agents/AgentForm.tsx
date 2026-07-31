import type { Channel } from "../../api/types";
import { FormField } from "../../components/FormField";
import { AgentAvatar, agentAvatarOptions } from "./agentAvatars";
import type { AgentDraft } from "./agentForm";
import { ScheduleEditor } from "./ScheduleEditor";

const toneOptions = [
  "Profissional e acolhedor",
  "Direto e objetivo",
  "Consultivo",
  "Informal e amigável",
  "Premium e discreto",
];

export function AgentForm({
  draft,
  channels,
  showChannel = false,
  disabled = false,
  onChange,
}: {
  draft: AgentDraft;
  channels?: Channel[];
  showChannel?: boolean;
  disabled?: boolean;
  onChange: (draft: AgentDraft) => void;
}) {
  function change<K extends keyof AgentDraft>(key: K, value: AgentDraft[K]) {
    onChange({ ...draft, [key]: value });
  }

  return (
    <div className="agent-form">
      <section className="form-section">
        <div className="form-section__heading">
          <span>1</span>
          <div>
            <h2>Identidade e função</h2>
            <p>Defina quem este funcionário é e qual resultado deve buscar.</p>
          </div>
        </div>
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
          <FormField
            label="Nome do Funcionário Virtual"
            name="agent_name"
            maxLength={255}
            value={draft.name}
            disabled={disabled}
            onChange={(event) => change("name", event.target.value)}
            required
          />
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
            <small>
              Descreva o estilo, não regras operacionais. Regras entram no campo abaixo.
            </small>
          </label>
          <label className="form-field">
            <span>Tom de comunicação</span>
            <select
              value={draft.communicationTone}
              disabled={disabled}
              onChange={(event) => change("communicationTone", event.target.value)}
              required
            >
              {toneOptions.map((tone) => (
                <option key={tone} value={tone}>
                  {tone}
                </option>
              ))}
            </select>
          </label>
          <label className="form-field form-field--wide">
            <span>Regras de comportamento</span>
            <textarea
              maxLength={2000}
              rows={5}
              value={draft.behaviorRulesText}
              disabled={disabled}
              placeholder={"Uma regra por linha\nNunca inventar informações\nEncaminhar dúvidas sem evidência"}
              onChange={(event) => change("behaviorRulesText", event.target.value)}
            />
            <small>
              Uma regra por linha, até 50 regras. Prefira comandos objetivos, como
              “Não inventar valores” ou “Chamar humano quando faltar evidência”.
            </small>
          </label>
        </div>
      </section>

      <section className="form-section">
        <div className="form-section__heading">
          <span>2</span>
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
    </div>
  );
}

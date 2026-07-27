import { Clock3, Plus, Trash2 } from "lucide-react";

import type { AgentDraft } from "./agentForm";
import { weekdays } from "./agentForm";

export function ScheduleEditor({
  draft,
  onChange,
  disabled = false,
}: {
  draft: AgentDraft;
  onChange: (draft: AgentDraft) => void;
  disabled?: boolean;
}) {
  function setMode(mode: AgentDraft["scheduleMode"]) {
    onChange({ ...draft, scheduleMode: mode });
  }

  function setDayEnabled(day: (typeof weekdays)[number]["key"], enabled: boolean) {
    onChange({
      ...draft,
      weeklySchedule: {
        ...draft.weeklySchedule,
        [day]: enabled ? [{ start: "08:00", end: "18:00" }] : [],
      },
    });
  }

  function updateWindow(
    day: (typeof weekdays)[number]["key"],
    index: number,
    field: "start" | "end",
    value: string,
  ) {
    const windows = [...(draft.weeklySchedule[day] ?? [])];
    windows[index] = { ...windows[index], [field]: value };
    onChange({
      ...draft,
      weeklySchedule: { ...draft.weeklySchedule, [day]: windows },
    });
  }

  function addWindow(day: (typeof weekdays)[number]["key"]) {
    onChange({
      ...draft,
      weeklySchedule: {
        ...draft.weeklySchedule,
        [day]: [...(draft.weeklySchedule[day] ?? []), { start: "13:00", end: "18:00" }],
      },
    });
  }

  function removeWindow(day: (typeof weekdays)[number]["key"], index: number) {
    onChange({
      ...draft,
      weeklySchedule: {
        ...draft.weeklySchedule,
        [day]: (draft.weeklySchedule[day] ?? []).filter(
          (_, windowIndex) => windowIndex !== index,
        ),
      },
    });
  }

  return (
    <div className="schedule-editor">
      <div className="schedule-modes">
        <label>
          <input
            type="radio"
            name="schedule_mode"
            checked={draft.scheduleMode === "always"}
            disabled={disabled}
            onChange={() => setMode("always")}
          />
          <span>
            <strong>24 horas, todos os dias</strong>
            <small>Agenda vazia no backend: sempre disponível.</small>
          </span>
        </label>
        <label>
          <input
            type="radio"
            name="schedule_mode"
            checked={draft.scheduleMode === "custom"}
            disabled={disabled}
            onChange={() => setMode("custom")}
          />
          <span>
            <strong>Horários personalizados</strong>
            <small>Fora dos intervalos, aplica o comportamento escolhido.</small>
          </span>
        </label>
      </div>

      {draft.scheduleMode === "custom" && (
        <div className="schedule-days">
          {weekdays.map(({ key, label }) => {
            const windows = draft.weeklySchedule[key] ?? [];
            const enabled = windows.length > 0;
            return (
              <div className="schedule-day" key={key}>
                <label className="day-toggle">
                  <input
                    type="checkbox"
                    checked={enabled}
                    disabled={disabled}
                    onChange={(event) => setDayEnabled(key, event.target.checked)}
                  />
                  <span>{label}</span>
                </label>
                <div className="day-windows">
                  {!enabled ? (
                    <span className="closed-label">Fechado</span>
                  ) : (
                    windows.map((window, index) => (
                      <div className="time-window" key={`${key}-${index}`}>
                        <Clock3 size={15} />
                        <input
                          aria-label={`Início de ${label}`}
                          type="time"
                          value={window.start.slice(0, 5)}
                          disabled={disabled}
                          onChange={(event) =>
                            updateWindow(key, index, "start", event.target.value)
                          }
                        />
                        <span>até</span>
                        <input
                          aria-label={`Fim de ${label}`}
                          type="time"
                          value={window.end.slice(0, 5)}
                          disabled={disabled}
                          onChange={(event) =>
                            updateWindow(key, index, "end", event.target.value)
                          }
                        />
                        {windows.length > 1 && !disabled && (
                          <button
                            aria-label={`Remover intervalo de ${label}`}
                            type="button"
                            onClick={() => removeWindow(key, index)}
                          >
                            <Trash2 size={15} />
                          </button>
                        )}
                      </div>
                    ))
                  )}
                </div>
                {enabled && !disabled && (
                  <button
                    className="add-window"
                    type="button"
                    onClick={() => addWindow(key)}
                  >
                    <Plus size={14} /> Intervalo
                  </button>
                )}
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
}

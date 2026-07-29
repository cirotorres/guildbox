import {
  Ban,
  CalendarDays,
  ChevronLeft,
  ChevronRight,
  Clock3,
  Plus,
  Settings2,
  Trash2,
  UserRound,
  X,
} from "lucide-react";
import { useCallback, useEffect, useMemo, useState } from "react";

import { ApiError } from "../api/client";
import { schedulingApi } from "../api/scheduling";
import type {
  Appointment,
  AppointmentStatus,
  AvailabilityBlock,
  AvailableSlot,
  SchedulableService,
  SchedulingProfessional,
} from "../api/types";
import { useAuth } from "../auth/AuthContext";
import { Alert } from "../components/Feedback";
import {
  EmptyPanel,
  PageHeader,
  PageSkeleton,
  StatusBadge,
} from "../components/PageElements";

const weekdays = [
  "Segunda",
  "Terça",
  "Quarta",
  "Quinta",
  "Sexta",
  "Sábado",
  "Domingo",
];

const statusLabels: Record<
  AppointmentStatus,
  { label: string; tone: "success" | "warning" | "neutral" }
> = {
  confirmed: { label: "Confirmado", tone: "success" },
  cancelled: { label: "Cancelado", tone: "warning" },
  completed: { label: "Concluído", tone: "neutral" },
  no_show: { label: "Não compareceu", tone: "warning" },
};

type RuleDraft = {
  key: string;
  weekday: number;
  start_time: string;
  end_time: string;
};

type ProfessionalDraft = {
  id?: string;
  name: string;
  timezone: string;
  active: boolean;
  serviceIds: string[];
  rules: RuleDraft[];
};

function localDate(offsetDays = 0) {
  const value = new Date();
  value.setDate(value.getDate() + offsetDays);
  return [
    value.getFullYear(),
    String(value.getMonth() + 1).padStart(2, "0"),
    String(value.getDate()).padStart(2, "0"),
  ].join("-");
}

function formatLocalDate(value: Date) {
  return [
    value.getFullYear(),
    String(value.getMonth() + 1).padStart(2, "0"),
    String(value.getDate()).padStart(2, "0"),
  ].join("-");
}

function startOfDate(value: string) {
  return new Date(`${value}T00:00:00`).toISOString();
}

function afterDate(value: string) {
  const date = new Date(`${value}T00:00:00`);
  date.setDate(date.getDate() + 1);
  return date.toISOString();
}

function formatDateTime(value: string) {
  return new Intl.DateTimeFormat("pt-BR", {
    dateStyle: "medium",
    timeStyle: "short",
  }).format(new Date(value));
}

function formatTime(value: string) {
  return new Intl.DateTimeFormat("pt-BR", {
    hour: "2-digit",
    minute: "2-digit",
  }).format(new Date(value));
}

function formatMoney(value: string | null, currency: string) {
  if (value === null) return "Sob consulta";
  return new Intl.NumberFormat("pt-BR", {
    style: "currency",
    currency,
  }).format(Number(value));
}

function monthStartDate(value: Date) {
  return new Date(value.getFullYear(), value.getMonth(), 1);
}

function monthEndDate(value: Date) {
  return new Date(value.getFullYear(), value.getMonth() + 1, 0);
}

function monthLabel(value: Date) {
  const label = new Intl.DateTimeFormat("pt-BR", {
    month: "long",
    year: "numeric",
  }).format(value);
  return label.charAt(0).toUpperCase() + label.slice(1);
}

function appointmentDay(value: Appointment) {
  return formatLocalDate(new Date(value.starts_at));
}

function channelLabel(appointment: Appointment) {
  if (appointment.channel_label) return appointment.channel_label;
  if (appointment.channel_type === "instagram") return "Instagram";
  if (appointment.channel_type === "whatsapp") return "WhatsApp";
  return appointment.channel_name;
}

function message(caught: unknown, fallback: string) {
  return caught instanceof ApiError ? caught.message : fallback;
}

export function AppointmentsPage() {
  const { user } = useAuth();
  const isOwner = user?.role === "owner";
  const [tab, setTab] = useState<"agenda" | "professionals">("agenda");
  const [appointments, setAppointments] = useState<Appointment[]>([]);
  const [services, setServices] = useState<SchedulableService[]>([]);
  const [professionals, setProfessionals] = useState<SchedulingProfessional[]>([]);
  const [blocks, setBlocks] = useState<AvailabilityBlock[]>([]);
  const [dateFrom, setDateFrom] = useState(localDate());
  const [dateUntil, setDateUntil] = useState(localDate(30));
  const [calendarMonth, setCalendarMonth] = useState(() =>
    monthStartDate(new Date()),
  );
  const [monthAppointments, setMonthAppointments] = useState<Appointment[]>([]);
  const [status, setStatus] = useState<AppointmentStatus | "">("");
  const [professionalFilter, setProfessionalFilter] = useState("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [success, setSuccess] = useState("");
  const [appointmentModal, setAppointmentModal] = useState(false);
  const [selectedAppointment, setSelectedAppointment] =
    useState<Appointment | null>(null);
  const [cancelTarget, setCancelTarget] = useState<Appointment | null>(null);
  const [deleteTarget, setDeleteTarget] = useState<Appointment | null>(null);
  const [professionalDraft, setProfessionalDraft] =
    useState<ProfessionalDraft | null>(null);

  const loadReference = useCallback(async () => {
    const [serviceData, professionalData, blockData] = await Promise.all([
      schedulingApi.services(),
      schedulingApi.professionals(),
      schedulingApi.blocks(),
    ]);
    setServices(serviceData);
    setProfessionals(professionalData);
    setBlocks(blockData);
  }, []);

  const loadAppointments = useCallback(async () => {
    const data = await schedulingApi.appointments({
      startsFrom: dateFrom ? startOfDate(dateFrom) : undefined,
      startsUntil: dateUntil ? afterDate(dateUntil) : undefined,
      professionalId: professionalFilter || undefined,
      status,
    });
    setAppointments(data);
  }, [dateFrom, dateUntil, professionalFilter, status]);

  const loadMonthAppointments = useCallback(async () => {
    const data = await schedulingApi.appointments({
      startsFrom: startOfDate(formatLocalDate(monthStartDate(calendarMonth))),
      startsUntil: afterDate(formatLocalDate(monthEndDate(calendarMonth))),
      professionalId: professionalFilter || undefined,
      status,
    });
    setMonthAppointments(data);
  }, [calendarMonth, professionalFilter, status]);

  const load = useCallback(async () => {
    setLoading(true);
    setError("");
    try {
      await Promise.all([loadReference(), loadAppointments()]);
    } catch (caught) {
      setError(message(caught, "Falha ao carregar a agenda."));
    } finally {
      setLoading(false);
    }
  }, [loadAppointments, loadReference]);

  useEffect(() => {
    void load();
  }, [load]);

  useEffect(() => {
    if (tab !== "agenda") return;
    void loadMonthAppointments().catch((caught) => {
      setError(message(caught, "Falha ao carregar o calendário da agenda."));
    });
  }, [loadMonthAppointments, tab]);

  const selectedCalendarDay = dateFrom && dateFrom === dateUntil ? dateFrom : "";
  const appointmentsByDay = useMemo(() => {
    return monthAppointments.reduce<Record<string, Appointment[]>>(
      (accumulator, appointment) => {
        const day = appointmentDay(appointment);
        accumulator[day] = [...(accumulator[day] ?? []), appointment];
        return accumulator;
      },
      {},
    );
  }, [monthAppointments]);

  function editProfessional(professional?: SchedulingProfessional) {
    setProfessionalDraft({
      id: professional?.id,
      name: professional?.name ?? "",
      timezone: professional?.timezone ?? "America/Fortaleza",
      active: professional?.active ?? true,
      serviceIds:
        professional?.services.map((service) => service.service_id) ?? [],
      rules:
        professional?.availability_rules.map((rule) => ({
          key: rule.id,
          weekday: rule.weekday,
          start_time: rule.start_time.slice(0, 5),
          end_time: rule.end_time.slice(0, 5),
        })) ?? [],
    });
  }

  return (
    <div className="workspace-page workspace-page--scheduling">
      <PageHeader
        eyebrow="Agenda interna"
        title="Agendamentos"
        description="Consulte horários reais, crie reservas e organize a disponibilidade da equipe."
        actions={
          <button
            className="button button--primary"
            type="button"
            onClick={() => setAppointmentModal(true)}
          >
            <Plus size={18} /> Novo agendamento
          </button>
        }
      />

      <div className="scheduling-tabs" role="tablist">
        <button
          className={tab === "agenda" ? "active" : ""}
          type="button"
          onClick={() => setTab("agenda")}
        >
          <CalendarDays size={17} /> Agenda
        </button>
        {isOwner && (
          <button
            className={tab === "professionals" ? "active" : ""}
            type="button"
            onClick={() => setTab("professionals")}
          >
            <UserRound size={17} /> Profissionais e horários
          </button>
        )}
      </div>

      {error && <Alert>{error}</Alert>}
      {success && <Alert tone="success">{success}</Alert>}

      {tab === "agenda" ? (
        <div className="scheduling-agenda-layout">
          <div className="scheduling-agenda-main">
            <section className="panel scheduling-filters">
              <label>
                De
                <input
                  type="date"
                  value={dateFrom}
                  onChange={(event) => setDateFrom(event.target.value)}
                />
              </label>
              <label>
                Até
                <input
                  type="date"
                  value={dateUntil}
                  min={dateFrom}
                  onChange={(event) => setDateUntil(event.target.value)}
                />
              </label>
              <label>
                Profissional
                <select
                  value={professionalFilter}
                  onChange={(event) => setProfessionalFilter(event.target.value)}
                >
                  <option value="">Todos</option>
                  {professionals.map((professional) => (
                    <option value={professional.id} key={professional.id}>
                      {professional.name}
                    </option>
                  ))}
                </select>
              </label>
              <label>
                Estado
                <select
                  value={status}
                  onChange={(event) =>
                    setStatus(event.target.value as AppointmentStatus | "")
                  }
                >
                  <option value="">Todos</option>
                  {Object.entries(statusLabels).map(([value, config]) => (
                    <option value={value} key={value}>
                      {config.label}
                    </option>
                  ))}
                </select>
              </label>
              <span>
                {appointments.length} agendamento
                {appointments.length === 1 ? "" : "s"}
              </span>
            </section>

            {loading ? (
              <PageSkeleton rows={6} />
            ) : appointments.length === 0 ? (
              <section className="panel">
                <EmptyPanel
                  icon={<CalendarDays />}
                  title="Nenhum agendamento neste período"
                  description="Crie uma reserva manual ou ajuste os filtros da agenda."
                  action={
                    <button
                      className="button button--primary"
                      type="button"
                      onClick={() => setAppointmentModal(true)}
                    >
                      Criar agendamento
                    </button>
                  }
                />
              </section>
            ) : (
              <section className="appointment-list">
                {appointments.map((appointment) => {
                  const state = statusLabels[appointment.status];
                  const service = appointment.items[0];
                  return (
                    <article className="appointment-card" key={appointment.id}>
                      <div className="appointment-date">
                        <strong>
                          {new Intl.DateTimeFormat("pt-BR", {
                            day: "2-digit",
                          }).format(new Date(appointment.starts_at))}
                        </strong>
                        <span>
                          {new Intl.DateTimeFormat("pt-BR", {
                            month: "short",
                          }).format(new Date(appointment.starts_at))}
                        </span>
                        <small>{formatTime(appointment.starts_at)}</small>
                      </div>
                      <div className="appointment-main">
                        <div>
                          <h2>{appointment.customer_name}</h2>
                          {(appointment.customer_contact ||
                            channelLabel(appointment)) && (
                            <div className="appointment-customer-meta">
                              {appointment.customer_contact && (
                                <span>{appointment.customer_contact}</span>
                              )}
                              {channelLabel(appointment) && (
                                <span>{channelLabel(appointment)}</span>
                              )}
                            </div>
                          )}
                          <p>
                            {service?.service_name ?? "Serviço indisponível"} ·{" "}
                            {appointment.professional_name}
                          </p>
                        </div>
                        <StatusBadge tone={state.tone}>{state.label}</StatusBadge>
                        <dl>
                          <div>
                            <dt>Duração</dt>
                            <dd>{service?.duration_minutes ?? 0} min</dd>
                          </div>
                          <div>
                            <dt>Valor</dt>
                            <dd>
                              {service
                                ? formatMoney(service.unit_price, service.currency)
                                : "—"}
                            </dd>
                          </div>
                          <div>
                            <dt>Origem</dt>
                            <dd>
                              {appointment.source === "agent"
                                ? "Funcionário Virtual"
                                : "Manual"}
                            </dd>
                          </div>
                        </dl>
                      </div>
                      <button
                        aria-label="Ver detalhes"
                        className="appointment-open"
                        type="button"
                        onClick={() => setSelectedAppointment(appointment)}
                      >
                        <ChevronRight />
                      </button>
                    </article>
                  );
                })}
              </section>
            )}
          </div>
          <ScheduleCalendar
            month={calendarMonth}
            selectedDay={selectedCalendarDay}
            appointmentsByDay={appointmentsByDay}
            onMonthChange={setCalendarMonth}
            onSelectDay={(day) => {
              setDateFrom(day);
              setDateUntil(day);
            }}
            onClear={() => {
              setDateFrom(localDate());
              setDateUntil(localDate(30));
              setCalendarMonth(monthStartDate(new Date()));
            }}
            showClear={Boolean(selectedCalendarDay)}
          />
        </div>
      ) : (
        <ProfessionalsPanel
          professionals={professionals}
          services={services}
          onCreate={() => editProfessional()}
          onEdit={editProfessional}
          onToggle={async (professional) => {
            setError("");
            try {
              await schedulingApi.updateProfessional(professional.id, {
                active: !professional.active,
              });
              setSuccess(
                professional.active
                  ? "Profissional inativado."
                  : "Profissional reativado.",
              );
              await loadReference();
            } catch (caught) {
              setError(message(caught, "Não foi possível alterar o profissional."));
            }
          }}
        />
      )}

      {appointmentModal && (
        <AppointmentDialog
          services={services}
          professionals={professionals.filter((professional) => professional.active)}
          onClose={() => setAppointmentModal(false)}
          onCreated={async () => {
            setAppointmentModal(false);
            setSuccess("Agendamento criado e horário reservado.");
            await Promise.all([loadAppointments(), loadMonthAppointments()]);
          }}
          onError={setError}
        />
      )}

      {selectedAppointment && (
        <AppointmentDetail
          appointment={selectedAppointment}
          onClose={() => setSelectedAppointment(null)}
          onCancel={() => {
            setCancelTarget(selectedAppointment);
            setSelectedAppointment(null);
          }}
          onDelete={() => {
            setDeleteTarget(selectedAppointment);
            setSelectedAppointment(null);
          }}
        />
      )}

      {cancelTarget && (
        <CancelDialog
          appointment={cancelTarget}
          onClose={() => setCancelTarget(null)}
          onCancelled={async () => {
            setCancelTarget(null);
            setSuccess("Agendamento cancelado e horário liberado.");
            await Promise.all([loadAppointments(), loadMonthAppointments()]);
          }}
          onError={setError}
        />
      )}

      {deleteTarget && (
        <DeleteAppointmentDialog
          appointment={deleteTarget}
          onClose={() => setDeleteTarget(null)}
          onDeleted={async () => {
            setDeleteTarget(null);
            setSuccess("Agendamento excluído da lista.");
            await Promise.all([loadAppointments(), loadMonthAppointments()]);
          }}
          onError={setError}
        />
      )}

      {professionalDraft && (
        <ProfessionalDialog
          draft={professionalDraft}
          services={services}
          blocks={blocks.filter(
            (block) => block.professional_id === professionalDraft.id,
          )}
          onClose={() => setProfessionalDraft(null)}
          onSaved={async () => {
            setProfessionalDraft(null);
            setSuccess("Profissional e disponibilidade atualizados.");
            await loadReference();
          }}
          onBlocksChanged={loadReference}
          onError={setError}
        />
      )}
    </div>
  );
}

function ScheduleCalendar({
  month,
  selectedDay,
  appointmentsByDay,
  onMonthChange,
  onSelectDay,
  onClear,
  showClear,
}: {
  month: Date;
  selectedDay: string;
  appointmentsByDay: Record<string, Appointment[]>;
  onMonthChange: (value: Date) => void;
  onSelectDay: (value: string) => void;
  onClear: () => void;
  showClear: boolean;
}) {
  const today = localDate();
  const days = useMemo(() => {
    const firstDay = monthStartDate(month);
    const lastDay = monthEndDate(month);
    const startOffset = firstDay.getDay();
    const cells: Array<{ key: string; date: Date | null }> = [];
    for (let index = 0; index < startOffset; index += 1) {
      cells.push({ key: `empty-${index}`, date: null });
    }
    for (let day = 1; day <= lastDay.getDate(); day += 1) {
      const date = new Date(month.getFullYear(), month.getMonth(), day);
      cells.push({ key: formatLocalDate(date), date });
    }
    return cells;
  }, [month]);

  function moveMonth(offset: number) {
    onMonthChange(new Date(month.getFullYear(), month.getMonth() + offset, 1));
  }

  return (
    <aside className="panel schedule-calendar" aria-label="Calendário da agenda">
      <header>
        <strong>{monthLabel(month)}</strong>
        <div>
          <button
            type="button"
            aria-label="Mês anterior"
            onClick={() => moveMonth(-1)}
          >
            <ChevronLeft size={16} />
          </button>
          <button
            type="button"
            aria-label="Próximo mês"
            onClick={() => moveMonth(1)}
          >
            <ChevronRight size={16} />
          </button>
        </div>
      </header>
      <div className="schedule-calendar__weekdays" aria-hidden="true">
        {["D", "S", "T", "Q", "Q", "S", "S"].map((weekday, index) => (
          <span key={`${weekday}-${index}`}>{weekday}</span>
        ))}
      </div>
      <div className="schedule-calendar__grid">
        {days.map((cell) => {
          if (!cell.date) {
            return <span className="schedule-calendar__empty" key={cell.key} />;
          }
          const dayKey = formatLocalDate(cell.date);
          const dayAppointments = appointmentsByDay[dayKey] ?? [];
          const isSelected = selectedDay === dayKey;
          const isToday = today === dayKey;
          return (
            <button
              className={[
                dayAppointments.length > 0 ? "has-appointments" : "",
                isSelected ? "is-selected" : "",
                isToday ? "is-today" : "",
              ]
                .filter(Boolean)
                .join(" ")}
              type="button"
              key={dayKey}
              title={
                dayAppointments.length > 0
                  ? `${dayAppointments.length} agendamento${
                      dayAppointments.length === 1 ? "" : "s"
                    }`
                  : "Sem agendamentos"
              }
              onClick={() => onSelectDay(dayKey)}
            >
              <span>{cell.date.getDate()}</span>
              {dayAppointments.length > 0 && <i aria-hidden="true" />}
            </button>
          );
        })}
      </div>
      {showClear && (
        <button className="schedule-calendar__clear" type="button" onClick={onClear}>
          Limpar filtro
        </button>
      )}
    </aside>
  );
}

function ProfessionalsPanel({
  professionals,
  services,
  onCreate,
  onEdit,
  onToggle,
}: {
  professionals: SchedulingProfessional[];
  services: SchedulableService[];
  onCreate: () => void;
  onEdit: (professional: SchedulingProfessional) => void;
  onToggle: (professional: SchedulingProfessional) => void;
}) {
  return (
    <section className="panel scheduling-professionals">
      <div className="section-heading">
        <div>
          <h2>Profissionais</h2>
          <p>Defina serviços executados e janelas reais de disponibilidade.</p>
        </div>
        <button className="button button--primary" type="button" onClick={onCreate}>
          <Plus size={17} /> Adicionar profissional
        </button>
      </div>
      {services.length === 0 && (
        <Alert tone="info">
          Cadastre um Serviço com duração e “requer agendamento” na Base de
          Conhecimento antes de associá-lo.
        </Alert>
      )}
      <div className="professional-grid">
        {professionals.map((professional) => (
          <article className="professional-card" key={professional.id}>
            <header>
              <span>
                <UserRound />
              </span>
              <div>
                <h3>{professional.name}</h3>
                <small>{professional.timezone}</small>
              </div>
              <StatusBadge tone={professional.active ? "success" : "neutral"}>
                {professional.active ? "Ativo" : "Inativo"}
              </StatusBadge>
            </header>
            <p>
              {professional.services.length
                ? professional.services
                    .map((service) => service.service_name)
                    .join(", ")
                : "Nenhum serviço associado"}
            </p>
            <dl>
              <div>
                <dt>Serviços</dt>
                <dd>{professional.services.length}</dd>
              </div>
              <div>
                <dt>Janelas semanais</dt>
                <dd>{professional.availability_rules.length}</dd>
              </div>
            </dl>
            <footer>
              <button
                className="button button--secondary"
                type="button"
                onClick={() => onEdit(professional)}
              >
                <Settings2 size={16} /> Configurar
              </button>
              <button
                className="inline-action"
                type="button"
                onClick={() => onToggle(professional)}
              >
                {professional.active ? "Inativar" : "Reativar"}
              </button>
            </footer>
          </article>
        ))}
      </div>
    </section>
  );
}

function AppointmentDialog({
  services,
  professionals,
  onClose,
  onCreated,
  onError,
}: {
  services: SchedulableService[];
  professionals: SchedulingProfessional[];
  onClose: () => void;
  onCreated: () => Promise<void>;
  onError: (message: string) => void;
}) {
  const [serviceId, setServiceId] = useState("");
  const [professionalId, setProfessionalId] = useState("");
  const [date, setDate] = useState(localDate(1));
  const [slots, setSlots] = useState<AvailableSlot[]>([]);
  const [slotValue, setSlotValue] = useState("");
  const [customerName, setCustomerName] = useState("");
  const [customerContact, setCustomerContact] = useState("");
  const [notes, setNotes] = useState("");
  const [loadingSlots, setLoadingSlots] = useState(false);
  const [saving, setSaving] = useState(false);
  const [idempotencyKey] = useState(() => crypto.randomUUID());

  const eligibleProfessionals = useMemo(
    () =>
      professionals.filter(
        (professional) =>
          !serviceId ||
          professional.services.some(
            (service) => service.service_id === serviceId,
          ),
      ),
    [professionals, serviceId],
  );

  useEffect(() => {
    setProfessionalId("");
    setSlotValue("");
  }, [serviceId]);

  useEffect(() => {
    if (!serviceId || !date) {
      setSlots([]);
      return;
    }
    setLoadingSlots(true);
    schedulingApi
      .slots(serviceId, date, professionalId || undefined)
      .then(setSlots)
      .catch((caught) =>
        onError(message(caught, "Não foi possível consultar os horários.")),
      )
      .finally(() => setLoadingSlots(false));
  }, [date, onError, professionalId, serviceId]);

  const selectedSlot = slots.find((slot) => slot.starts_at === slotValue);
  const selectedService = services.find((service) => service.id === serviceId);

  async function submit() {
    if (!selectedSlot || !customerName.trim()) return;
    setSaving(true);
    onError("");
    try {
      await schedulingApi.createAppointment({
        service_id: serviceId,
        professional_id: selectedSlot.professional_id,
        starts_at: selectedSlot.starts_at,
        customer_name: customerName.trim(),
        customer_contact: customerContact.trim() || undefined,
        notes: notes.trim() || undefined,
        idempotency_key: idempotencyKey,
      });
      await onCreated();
    } catch (caught) {
      onError(message(caught, "Não foi possível criar o agendamento."));
    } finally {
      setSaving(false);
    }
  }

  return (
    <Modal title="Novo agendamento" onClose={onClose} wide>
      <div className="appointment-create-grid">
        <div className="appointment-form">
          <label>
            Nome do cliente
            <input
              autoFocus
              value={customerName}
              onChange={(event) => setCustomerName(event.target.value)}
              placeholder="Cliente eventual"
            />
          </label>
          <label>
            Contato
            <input
              value={customerContact}
              onChange={(event) => setCustomerContact(event.target.value)}
              placeholder="@instagram ou telefone"
            />
          </label>
          <label>
            Serviço
            <select
              value={serviceId}
              onChange={(event) => setServiceId(event.target.value)}
            >
              <option value="">Selecione</option>
              {services.map((service) => (
                <option value={service.id} key={service.id}>
                  {service.name} · {service.duration_minutes} min
                </option>
              ))}
            </select>
          </label>
          <label>
            Profissional
            <select
              value={professionalId}
              disabled={!serviceId}
              onChange={(event) => {
                setProfessionalId(event.target.value);
                setSlotValue("");
              }}
            >
              <option value="">Qualquer disponível</option>
              {eligibleProfessionals.map((professional) => (
                <option value={professional.id} key={professional.id}>
                  {professional.name}
                </option>
              ))}
            </select>
          </label>
          <label>
            Data
            <input
              type="date"
              min={localDate()}
              value={date}
              onChange={(event) => {
                setDate(event.target.value);
                setSlotValue("");
              }}
            />
          </label>
          <label>
            Horário
            <select
              value={slotValue}
              disabled={!serviceId || loadingSlots}
              onChange={(event) => setSlotValue(event.target.value)}
            >
              <option value="">
                {loadingSlots
                  ? "Consultando…"
                  : slots.length
                    ? "Selecione"
                    : "Nenhum horário disponível"}
              </option>
              {slots.map((slot) => (
                <option
                  value={slot.starts_at}
                  key={`${slot.professional_id}-${slot.starts_at}`}
                >
                  {formatTime(slot.starts_at)} · {slot.professional_name}
                </option>
              ))}
            </select>
          </label>
          <label className="field-full">
            Observações
            <textarea
              rows={3}
              value={notes}
              onChange={(event) => setNotes(event.target.value)}
              placeholder="Preferências, recados ou detalhes do atendimento…"
            />
          </label>
        </div>
        <aside className="appointment-preview">
          <span>Prévia do agendamento</span>
          <h3>{customerName.trim() || "Cliente eventual"}</h3>
          <p>
            <CalendarDays size={15} />
            {selectedSlot
              ? formatDateTime(selectedSlot.starts_at)
              : "Data e hora ainda não escolhidas"}
          </p>
          <p>
            <UserRound size={15} />
            {selectedSlot?.professional_name ?? "Sem profissional"}
          </p>
          <div>
            <strong>{selectedService?.name ?? "Selecione um serviço"}</strong>
            <span>
              {selectedService
                ? formatMoney(
                    selectedService.price_amount,
                    selectedService.currency,
                  )
                : "—"}
            </span>
          </div>
        </aside>
      </div>
      <div className="modal-actions">
        <button className="button button--secondary" type="button" onClick={onClose}>
          Cancelar
        </button>
        <button
          className="button button--primary"
          disabled={!selectedSlot || !customerName.trim() || saving}
          type="button"
          onClick={() => void submit()}
        >
          {saving ? "Criando…" : "Criar agendamento"}
        </button>
      </div>
    </Modal>
  );
}

function AppointmentDetail({
  appointment,
  onClose,
  onCancel,
  onDelete,
}: {
  appointment: Appointment;
  onClose: () => void;
  onCancel: () => void;
  onDelete: () => void;
}) {
  const state = statusLabels[appointment.status];
  const contact = appointment.customer_contact || "Não informado";
  const channel = channelLabel(appointment) || "Não informado";
  return (
    <Modal title="Detalhes do agendamento" onClose={onClose}>
      <div className="appointment-detail">
        <div className="appointment-detail__heading">
          <span>
            <CalendarDays />
          </span>
          <div>
            <div className="appointment-detail__title-row">
              <h3>{appointment.customer_name}</h3>
              <StatusBadge tone={state.tone}>{state.label}</StatusBadge>
            </div>
            <p>
              <CalendarDays size={14} />
              {formatDateTime(appointment.starts_at)}
            </p>
          </div>
        </div>

        <dl className="appointment-detail__facts">
          <div>
            <dt>Profissional</dt>
            <dd>{appointment.professional_name}</dd>
          </div>
          <div>
            <dt>Contato</dt>
            <dd>{contact}</dd>
          </div>
          <div>
            <dt>Canal</dt>
            <dd>{channel}</dd>
          </div>
          <div>
            <dt>Origem</dt>
            <dd>
              {appointment.source === "agent"
                ? "Funcionário Virtual"
                : "Criação manual"}
            </dd>
          </div>
          <div>
            <dt>Fuso</dt>
            <dd>{appointment.timezone}</dd>
          </div>
        </dl>
        {appointment.items.map((item) => (
          <div className="appointment-detail__service" key={item.id}>
            <div>
              <strong>{item.service_name}</strong>
              <small>{item.duration_minutes} minutos</small>
            </div>
            <strong>{formatMoney(item.unit_price, item.currency)}</strong>
          </div>
        ))}
        {appointment.notes && (
          <div className="appointment-detail__notes">
            <strong>Observações</strong>
            <p>{appointment.notes}</p>
          </div>
        )}
        {appointment.cancellation_reason && (
          <Alert>
            Cancelamento: {appointment.cancellation_reason}
          </Alert>
        )}
      </div>
      <div className="modal-actions">
        <button className="button button--secondary" type="button" onClick={onClose}>
          Fechar
        </button>
        {appointment.status === "confirmed" && (
          <button className="button button--danger" type="button" onClick={onCancel}>
            <Ban size={16} /> Cancelar agendamento
          </button>
        )}
        {appointment.status === "cancelled" && (
          <button className="button button--danger" type="button" onClick={onDelete}>
            <Trash2 size={16} /> Excluir registro
          </button>
        )}
      </div>
    </Modal>
  );
}

function CancelDialog({
  appointment,
  onClose,
  onCancelled,
  onError,
}: {
  appointment: Appointment;
  onClose: () => void;
  onCancelled: () => Promise<void>;
  onError: (message: string) => void;
}) {
  const [reason, setReason] = useState("");
  const [busy, setBusy] = useState(false);

  async function cancel() {
    setBusy(true);
    try {
      await schedulingApi.cancelAppointment(appointment.id, reason.trim());
      await onCancelled();
    } catch (caught) {
      onError(message(caught, "Não foi possível cancelar o agendamento."));
    } finally {
      setBusy(false);
    }
  }

  return (
    <Modal title="Cancelar agendamento" onClose={onClose}>
      <Alert>
        O horário será liberado para novas reservas. O histórico permanecerá
        registrado.
      </Alert>
      <label className="modal-field">
        Motivo do cancelamento
        <textarea
          autoFocus
          rows={4}
          value={reason}
          onChange={(event) => setReason(event.target.value)}
          placeholder="Ex.: cliente solicitou cancelamento"
        />
      </label>
      <div className="modal-actions">
        <button className="button button--secondary" type="button" onClick={onClose}>
          Voltar
        </button>
        <button
          className="button button--danger"
          disabled={reason.trim().length < 3 || busy}
          type="button"
          onClick={() => void cancel()}
        >
          {busy ? "Cancelando…" : "Confirmar cancelamento"}
        </button>
      </div>
    </Modal>
  );
}

function DeleteAppointmentDialog({
  appointment,
  onClose,
  onDeleted,
  onError,
}: {
  appointment: Appointment;
  onClose: () => void;
  onDeleted: () => Promise<void>;
  onError: (message: string) => void;
}) {
  const [busy, setBusy] = useState(false);

  async function remove() {
    setBusy(true);
    try {
      await schedulingApi.deleteAppointment(appointment.id);
      await onDeleted();
    } catch (caught) {
      onError(message(caught, "Não foi possível excluir o agendamento."));
    } finally {
      setBusy(false);
    }
  }

  return (
    <Modal title="Excluir agendamento" onClose={onClose}>
      <Alert>
        Esta ação remove permanentemente o registro cancelado da lista. Para
        reservas ativas, cancele primeiro.
      </Alert>
      <div className="appointment-delete-summary">
        <strong>{appointment.customer_name}</strong>
        <span>{formatDateTime(appointment.starts_at)}</span>
      </div>
      <div className="modal-actions">
        <button className="button button--secondary" type="button" onClick={onClose}>
          Voltar
        </button>
        <button
          className="button button--danger"
          disabled={busy}
          type="button"
          onClick={() => void remove()}
        >
          <Trash2 size={16} />
          {busy ? "Excluindo…" : "Excluir definitivamente"}
        </button>
      </div>
    </Modal>
  );
}

function ProfessionalDialog({
  draft,
  services,
  blocks,
  onClose,
  onSaved,
  onBlocksChanged,
  onError,
}: {
  draft: ProfessionalDraft;
  services: SchedulableService[];
  blocks: AvailabilityBlock[];
  onClose: () => void;
  onSaved: () => Promise<void>;
  onBlocksChanged: () => Promise<void>;
  onError: (message: string) => void;
}) {
  const [value, setValue] = useState(draft);
  const [saving, setSaving] = useState(false);
  const [blockStart, setBlockStart] = useState("");
  const [blockEnd, setBlockEnd] = useState("");
  const [blockReason, setBlockReason] = useState("");
  const [blockBusy, setBlockBusy] = useState(false);

  async function save() {
    if (!value.name.trim()) return;
    setSaving(true);
    onError("");
    try {
      const professional = value.id
        ? await schedulingApi.updateProfessional(value.id, {
            name: value.name.trim(),
            timezone: value.timezone,
            active: value.active,
          })
        : await schedulingApi.createProfessional({
            name: value.name.trim(),
            timezone: value.timezone,
          });
      await schedulingApi.replaceProfessionalServices(
        professional.id,
        value.serviceIds.map((serviceId) => ({ service_id: serviceId })),
      );
      await schedulingApi.replaceAvailability(
        professional.id,
        value.rules.map(({ weekday, start_time, end_time }) => ({
          weekday,
          start_time,
          end_time,
        })),
      );
      await onSaved();
    } catch (caught) {
      onError(message(caught, "Não foi possível salvar o profissional."));
    } finally {
      setSaving(false);
    }
  }

  async function createBlock() {
    if (!value.id || !blockStart || !blockEnd) return;
    setBlockBusy(true);
    try {
      await schedulingApi.createBlock({
        professional_id: value.id,
        starts_at: new Date(blockStart).toISOString(),
        ends_at: new Date(blockEnd).toISOString(),
        reason: blockReason.trim() || undefined,
      });
      setBlockStart("");
      setBlockEnd("");
      setBlockReason("");
      await onBlocksChanged();
    } catch (caught) {
      onError(message(caught, "Não foi possível criar o bloqueio."));
    } finally {
      setBlockBusy(false);
    }
  }

  return (
    <Modal
      title={value.id ? "Configurar profissional" : "Novo profissional"}
      onClose={onClose}
      wide
    >
      <div className="professional-editor">
        <section>
          <h3>Identificação e serviços</h3>
          <div className="professional-editor__identity">
            <label>
              Nome
              <input
                autoFocus
                value={value.name}
                onChange={(event) =>
                  setValue((current) => ({
                    ...current,
                    name: event.target.value,
                  }))
                }
              />
            </label>
            <label>
              Fuso horário
              <input
                value={value.timezone}
                onChange={(event) =>
                  setValue((current) => ({
                    ...current,
                    timezone: event.target.value,
                  }))
                }
              />
            </label>
          </div>
          <div className="service-checklist">
            {services.map((service) => (
              <label key={service.id}>
                <input
                  type="checkbox"
                  checked={value.serviceIds.includes(service.id)}
                  onChange={(event) =>
                    setValue((current) => ({
                      ...current,
                      serviceIds: event.target.checked
                        ? [...current.serviceIds, service.id]
                        : current.serviceIds.filter((id) => id !== service.id),
                    }))
                  }
                />
                <span>
                  <strong>{service.name}</strong>
                  <small>{service.duration_minutes} min</small>
                </span>
              </label>
            ))}
          </div>
        </section>

        <section>
          <div className="professional-editor__section-heading">
            <div>
              <h3>Disponibilidade semanal</h3>
              <p>É possível cadastrar mais de um turno no mesmo dia.</p>
            </div>
            <button
              className="button button--secondary"
              type="button"
              onClick={() =>
                setValue((current) => ({
                  ...current,
                  rules: [
                    ...current.rules,
                    {
                      key: crypto.randomUUID(),
                      weekday: 0,
                      start_time: "08:00",
                      end_time: "18:00",
                    },
                  ],
                }))
              }
            >
              <Plus size={15} /> Adicionar janela
            </button>
          </div>
          <div className="availability-editor">
            {value.rules.map((rule) => (
              <div key={rule.key}>
                <select
                  value={rule.weekday}
                  onChange={(event) =>
                    setValue((current) => ({
                      ...current,
                      rules: current.rules.map((item) =>
                        item.key === rule.key
                          ? { ...item, weekday: Number(event.target.value) }
                          : item,
                      ),
                    }))
                  }
                >
                  {weekdays.map((day, index) => (
                    <option value={index} key={day}>
                      {day}
                    </option>
                  ))}
                </select>
                <input
                  type="time"
                  value={rule.start_time}
                  onChange={(event) =>
                    setValue((current) => ({
                      ...current,
                      rules: current.rules.map((item) =>
                        item.key === rule.key
                          ? { ...item, start_time: event.target.value }
                          : item,
                      ),
                    }))
                  }
                />
                <span>até</span>
                <input
                  type="time"
                  value={rule.end_time}
                  onChange={(event) =>
                    setValue((current) => ({
                      ...current,
                      rules: current.rules.map((item) =>
                        item.key === rule.key
                          ? { ...item, end_time: event.target.value }
                          : item,
                      ),
                    }))
                  }
                />
                <button
                  aria-label="Remover janela"
                  type="button"
                  onClick={() =>
                    setValue((current) => ({
                      ...current,
                      rules: current.rules.filter(
                        (item) => item.key !== rule.key,
                      ),
                    }))
                  }
                >
                  <Trash2 size={16} />
                </button>
              </div>
            ))}
          </div>
        </section>

        {value.id && (
          <section>
            <h3>Bloqueios pontuais</h3>
            <div className="block-form">
              <label>
                Início
                <input
                  type="datetime-local"
                  value={blockStart}
                  onChange={(event) => setBlockStart(event.target.value)}
                />
              </label>
              <label>
                Fim
                <input
                  type="datetime-local"
                  value={blockEnd}
                  onChange={(event) => setBlockEnd(event.target.value)}
                />
              </label>
              <label>
                Motivo
                <input
                  value={blockReason}
                  onChange={(event) => setBlockReason(event.target.value)}
                  placeholder="Folga, reunião…"
                />
              </label>
              <button
                className="button button--secondary"
                disabled={!blockStart || !blockEnd || blockBusy}
                type="button"
                onClick={() => void createBlock()}
              >
                Bloquear
              </button>
            </div>
            <div className="block-list">
              {blocks.map((block) => (
                <div key={block.id}>
                  <Clock3 size={16} />
                  <span>
                    <strong>{formatDateTime(block.starts_at)}</strong>
                    <small>
                      até {formatDateTime(block.ends_at)} ·{" "}
                      {block.reason || "Sem motivo"}
                    </small>
                  </span>
                  <button
                    aria-label="Remover bloqueio"
                    type="button"
                    onClick={async () => {
                      try {
                        await schedulingApi.deleteBlock(block.id);
                        await onBlocksChanged();
                      } catch (caught) {
                        onError(
                          message(caught, "Não foi possível remover o bloqueio."),
                        );
                      }
                    }}
                  >
                    <Trash2 size={16} />
                  </button>
                </div>
              ))}
            </div>
          </section>
        )}
      </div>
      <div className="modal-actions">
        <button className="button button--secondary" type="button" onClick={onClose}>
          Cancelar
        </button>
        <button
          className="button button--primary"
          disabled={!value.name.trim() || saving}
          type="button"
          onClick={() => void save()}
        >
          {saving ? "Salvando…" : "Salvar configuração"}
        </button>
      </div>
    </Modal>
  );
}

function Modal({
  title,
  onClose,
  wide = false,
  children,
}: {
  title: string;
  onClose: () => void;
  wide?: boolean;
  children: React.ReactNode;
}) {
  useEffect(() => {
    const listener = (event: KeyboardEvent) => {
      if (event.key === "Escape") onClose();
    };
    document.addEventListener("keydown", listener);
    return () => document.removeEventListener("keydown", listener);
  }, [onClose]);

  return (
    <div className="scheduling-modal-backdrop" onMouseDown={onClose}>
      <div
        aria-modal="true"
        className={`scheduling-modal${wide ? " scheduling-modal--wide" : ""}`}
        role="dialog"
        onMouseDown={(event) => event.stopPropagation()}
      >
        <header>
          <div>
            <span>
              <CalendarDays size={20} />
            </span>
            <h2>{title}</h2>
          </div>
          <button aria-label="Fechar" type="button" onClick={onClose}>
            <X size={19} />
          </button>
        </header>
        <div className="scheduling-modal__body">{children}</div>
      </div>
    </div>
  );
}

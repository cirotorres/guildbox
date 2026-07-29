import { apiRequest } from "./client";
import type {
  Appointment,
  AppointmentStatus,
  AvailabilityBlock,
  AvailabilityRule,
  AvailableSlot,
  SchedulableService,
  SchedulingProfessional,
} from "./types";

function queryString(values: Record<string, string | undefined>) {
  const query = new URLSearchParams();
  Object.entries(values).forEach(([key, value]) => {
    if (value) query.set(key, value);
  });
  const serialized = query.toString();
  return serialized ? `?${serialized}` : "";
}

export const schedulingApi = {
  services() {
    return apiRequest<SchedulableService[]>("/scheduling/services");
  },

  professionals(includeInactive = true) {
    return apiRequest<SchedulingProfessional[]>(
      `/scheduling/professionals?include_inactive=${String(includeInactive)}`,
    );
  },

  createProfessional(data: { name: string; timezone: string }) {
    return apiRequest<SchedulingProfessional>("/scheduling/professionals", {
      method: "POST",
      body: JSON.stringify(data),
    });
  },

  updateProfessional(
    id: string,
    data: { name?: string; timezone?: string; active?: boolean },
  ) {
    return apiRequest<SchedulingProfessional>(`/scheduling/professionals/${id}`, {
      method: "PATCH",
      body: JSON.stringify(data),
    });
  },

  replaceProfessionalServices(
    id: string,
    services: Array<{
      service_id: string;
      duration_override_minutes?: number | null;
    }>,
  ) {
    return apiRequest<SchedulingProfessional>(
      `/scheduling/professionals/${id}/services`,
      {
        method: "PUT",
        body: JSON.stringify({ services }),
      },
    );
  },

  replaceAvailability(
    id: string,
    rules: Array<
      Pick<AvailabilityRule, "weekday" | "start_time" | "end_time">
    >,
  ) {
    return apiRequest<SchedulingProfessional>(
      `/scheduling/professionals/${id}/availability`,
      {
        method: "PUT",
        body: JSON.stringify({ rules }),
      },
    );
  },

  slots(serviceId: string, date: string, professionalId?: string) {
    return apiRequest<AvailableSlot[]>(
      `/scheduling/slots${queryString({
        service_id: serviceId,
        target_date: date,
        professional_id: professionalId,
      })}`,
    );
  },

  appointments(filters: {
    startsFrom?: string;
    startsUntil?: string;
    professionalId?: string;
    status?: AppointmentStatus | "";
  }) {
    return apiRequest<Appointment[]>(
      `/scheduling/appointments${queryString({
        starts_from: filters.startsFrom,
        starts_until: filters.startsUntil,
        professional_id: filters.professionalId,
        status: filters.status || undefined,
      })}`,
    );
  },

  createAppointment(data: {
    service_id: string;
    professional_id: string;
    starts_at: string;
    customer_name: string;
    customer_contact?: string;
    notes?: string;
    idempotency_key: string;
  }) {
    return apiRequest<Appointment>("/scheduling/appointments", {
      method: "POST",
      body: JSON.stringify(data),
    });
  },

  cancelAppointment(id: string, reason: string) {
    return apiRequest<Appointment>(`/scheduling/appointments/${id}/cancel`, {
      method: "POST",
      body: JSON.stringify({ reason }),
    });
  },

  deleteAppointment(id: string) {
    return apiRequest<void>(`/scheduling/appointments/${id}`, {
      method: "DELETE",
    });
  },

  blocks(professionalId?: string) {
    return apiRequest<AvailabilityBlock[]>(
      `/scheduling/availability-blocks${queryString({
        professional_id: professionalId,
      })}`,
    );
  },

  createBlock(data: {
    professional_id: string;
    starts_at: string;
    ends_at: string;
    reason?: string;
  }) {
    return apiRequest<AvailabilityBlock>("/scheduling/availability-blocks", {
      method: "POST",
      body: JSON.stringify(data),
    });
  },

  deleteBlock(id: string) {
    return apiRequest<void>(`/scheduling/availability-blocks/${id}`, {
      method: "DELETE",
    });
  },
};

import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { saveAccessToken } from "../../../auth/session";
import { schedulingApi } from "../../../api/scheduling";

function response(body: unknown, status = 200) {
  return new Response(body === undefined ? null : JSON.stringify(body), {
    status,
    headers: { "Content-Type": "application/json" },
  });
}

describe("API de agendamentos", () => {
  beforeEach(() => {
    sessionStorage.clear();
    saveAccessToken("token");
  });

  afterEach(() => {
    vi.restoreAllMocks();
    vi.unstubAllGlobals();
  });

  it("consulta slots com serviço, data e profissional opcionais", async () => {
    const fetchMock = vi.fn().mockResolvedValue(response([]));
    vi.stubGlobal("fetch", fetchMock);

    await schedulingApi.slots("service-1", "2026-07-28", "professional-1");

    const [url, request] = fetchMock.mock.calls[0] as [string, RequestInit];
    const parsed = new URL(url);
    expect(parsed.pathname).toMatch(/\/scheduling\/slots$/);
    expect(Object.fromEntries(parsed.searchParams)).toEqual({
      service_id: "service-1",
      target_date: "2026-07-28",
      professional_id: "professional-1",
    });
    expect(new Headers(request.headers).get("Authorization")).toBe("Bearer token");
  });

  it("cria uma reserva com chave de idempotência", async () => {
    const fetchMock = vi.fn().mockResolvedValue(response({ id: "appointment-1" }));
    vi.stubGlobal("fetch", fetchMock);

    await schedulingApi.createAppointment({
      service_id: "service-1",
      professional_id: "professional-1",
      starts_at: "2026-07-28T12:00:00Z",
      customer_name: "Cliente teste",
      customer_contact: "@cliente",
      notes: "Primeira visita",
      idempotency_key: "manual-1",
    });

    const [url, request] = fetchMock.mock.calls[0] as [string, RequestInit];
    expect(url).toMatch(/\/scheduling\/appointments$/);
    expect(request.method).toBe("POST");
    expect(JSON.parse(String(request.body))).toEqual({
      service_id: "service-1",
      professional_id: "professional-1",
      starts_at: "2026-07-28T12:00:00Z",
      customer_name: "Cliente teste",
      customer_contact: "@cliente",
      notes: "Primeira visita",
      idempotency_key: "manual-1",
    });
  });

  it("salva os serviços e horários semanais do profissional", async () => {
    const fetchMock = vi
      .fn()
      .mockResolvedValueOnce(response({ id: "professional-1" }))
      .mockResolvedValueOnce(response({ id: "professional-1" }));
    vi.stubGlobal("fetch", fetchMock);

    await schedulingApi.replaceProfessionalServices("professional-1", [
      { service_id: "service-1", duration_override_minutes: 45 },
    ]);
    await schedulingApi.replaceAvailability("professional-1", [
      { weekday: 1, start_time: "08:00:00", end_time: "12:00:00" },
    ]);

    expect(fetchMock.mock.calls[0][0]).toMatch(
      /\/scheduling\/professionals\/professional-1\/services$/,
    );
    expect((fetchMock.mock.calls[0][1] as RequestInit).method).toBe("PUT");
    expect(
      JSON.parse(String((fetchMock.mock.calls[0][1] as RequestInit).body)),
    ).toEqual({
      services: [
        { service_id: "service-1", duration_override_minutes: 45 },
      ],
    });

    expect(fetchMock.mock.calls[1][0]).toMatch(
      /\/scheduling\/professionals\/professional-1\/availability$/,
    );
    expect(
      JSON.parse(String((fetchMock.mock.calls[1][1] as RequestInit).body)),
    ).toEqual({
      rules: [{ weekday: 1, start_time: "08:00:00", end_time: "12:00:00" }],
    });
  });

  it("cancela a reserva registrando o motivo", async () => {
    const fetchMock = vi.fn().mockResolvedValue(response({ id: "appointment-1" }));
    vi.stubGlobal("fetch", fetchMock);

    await schedulingApi.cancelAppointment(
      "appointment-1",
      "Cliente solicitou cancelamento",
    );

    const [url, request] = fetchMock.mock.calls[0] as [string, RequestInit];
    expect(url).toMatch(
      /\/scheduling\/appointments\/appointment-1\/cancel$/,
    );
    expect(request.method).toBe("POST");
    expect(JSON.parse(String(request.body))).toEqual({
      reason: "Cliente solicitou cancelamento",
    });
  });
});

import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { saveAccessToken } from "../../../auth/session";
import { companiesApi } from "../../../api/companies";
import type { CompanyProfileFields } from "../../../api/types";

function response(body: unknown, status = 200) {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "Content-Type": "application/json" },
  });
}

const profile: CompanyProfileFields = {
  public_name: "Barbearia Vintage",
  segment: "barbearia",
  short_description: null,
  main_offers: ["Corte"],
  differentiators: [],
  not_served: [],
  address: "Rua das Acácias, 128",
  reference_point: null,
  service_hours: null,
  holidays: null,
  payment_methods: ["PIX"],
  parking_or_access: null,
  official_contacts: [],
};

describe("API do Perfil da Empresa", () => {
  beforeEach(() => {
    sessionStorage.clear();
    saveAccessToken("token");
  });

  afterEach(() => {
    vi.restoreAllMocks();
    vi.unstubAllGlobals();
  });

  it("lê e grava o perfil", async () => {
    const fetchMock = vi
      .fn()
      .mockResolvedValueOnce(response({ ...profile, completion: 0 }))
      .mockResolvedValueOnce(response({ ...profile, completion: 50 }));
    vi.stubGlobal("fetch", fetchMock);

    await companiesApi.getProfile();
    await companiesApi.updateProfile(profile);

    expect(fetchMock.mock.calls[0][0]).toMatch(/\/companies\/me\/profile$/);
    const request = fetchMock.mock.calls[1][1] as RequestInit;
    expect(fetchMock.mock.calls[1][0]).toMatch(/\/companies\/me\/profile$/);
    expect(request.method).toBe("PUT");
    expect(JSON.parse(String(request.body))).toEqual(profile);
  });
});

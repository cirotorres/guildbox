import { beforeEach, describe, expect, it } from "vitest";

import { clearAccessToken, getAccessToken, saveAccessToken } from "../../../auth/session";

describe("sessão local", () => {
  beforeEach(() => sessionStorage.clear());

  it("salva e remove o token apenas na sessão do navegador", () => {
    saveAccessToken("token-de-teste");
    expect(getAccessToken()).toBe("token-de-teste");

    clearAccessToken();
    expect(getAccessToken()).toBeNull();
  });
});

import { apiRequest } from "./client";
import type {
  AcceptInvitationResponse,
  DetailResponse,
  InvitationInfo,
  SignupResponse,
  TokenResponse,
  User,
} from "./types";

export const authApi = {
  login(email: string, password: string) {
    const body = new URLSearchParams({ username: email, password });
    return apiRequest<TokenResponse>(
      "/auth/login",
      {
        method: "POST",
        headers: { "Content-Type": "application/x-www-form-urlencoded" },
        body,
      },
      false,
    );
  },

  signup(data: {
    company_name: string;
    owner_name: string;
    email: string;
    password: string;
  }) {
    return apiRequest<SignupResponse>(
      "/auth/signup",
      { method: "POST", body: JSON.stringify(data) },
      false,
    );
  },

  me() {
    return apiRequest<User>("/auth/me");
  },

  forgotPassword(email: string) {
    return apiRequest<DetailResponse>(
      "/auth/forgot-password",
      { method: "POST", body: JSON.stringify({ email }) },
      false,
    );
  },

  resetPassword(token: string, newPassword: string) {
    return apiRequest<DetailResponse>(
      "/auth/reset-password",
      {
        method: "POST",
        body: JSON.stringify({ token, new_password: newPassword }),
      },
      false,
    );
  },

  invitation(token: string) {
    return apiRequest<InvitationInfo>(
      `/auth/invitation?token=${encodeURIComponent(token)}`,
      {},
      false,
    );
  },

  acceptInvitation(data: { token: string; name: string; password: string }) {
    return apiRequest<AcceptInvitationResponse>(
      "/auth/accept-invitation",
      { method: "POST", body: JSON.stringify(data) },
      false,
    );
  },
};

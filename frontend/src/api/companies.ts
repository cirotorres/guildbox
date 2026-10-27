import { apiRequest } from "./client";
import type {
  Company,
  CompanyProfile,
  CompanyProfileFields,
  Invitation,
  Readiness,
  User,
} from "./types";

export const companiesApi = {
  getMine() {
    return apiRequest<Company>("/companies/me");
  },

  updateMine(name: string) {
    return apiRequest<Company>("/companies/me", {
      method: "PATCH",
      body: JSON.stringify({ name }),
    });
  },

  readiness() {
    return apiRequest<Readiness>("/companies/me/readiness");
  },

  getProfile() {
    return apiRequest<CompanyProfile>("/companies/me/profile");
  },

  updateProfile(profile: CompanyProfileFields) {
    return apiRequest<CompanyProfile>("/companies/me/profile", {
      method: "PUT",
      body: JSON.stringify(profile),
    });
  },

  listUsers() {
    return apiRequest<User[]>("/companies/users");
  },

  removeUser(userId: string) {
    return apiRequest<void>(`/companies/users/${userId}`, { method: "DELETE" });
  },

  listInvitations() {
    return apiRequest<Invitation[]>("/companies/invitations");
  },

  invite(email: string) {
    return apiRequest<Invitation>("/companies/invitations", {
      method: "POST",
      body: JSON.stringify({ email }),
    });
  },

  revokeInvitation(invitationId: string) {
    return apiRequest<void>(`/companies/invitations/${invitationId}`, {
      method: "DELETE",
    });
  },
};

import { clearAccessToken, getAccessToken } from "../auth/session";

const configuredUrl = import.meta.env.VITE_API_URL || "http://localhost:8000/api/v1";
export const API_URL = configuredUrl.replace(/\/+$/, "");

type ValidationIssue = {
  loc?: Array<string | number>;
  msg?: string;
};

export class ApiError extends Error {
  constructor(
    public readonly status: number,
    message: string,
  ) {
    super(message);
    this.name = "ApiError";
  }
}

function errorMessage(payload: unknown, status: number): string {
  if (typeof payload === "object" && payload !== null && "detail" in payload) {
    const detail = (payload as { detail: unknown }).detail;
    if (typeof detail === "string") return detail;
    if (Array.isArray(detail)) {
      const issues = detail as ValidationIssue[];
      return issues
        .map((issue) => {
          const field = issue.loc?.at(-1);
          return `${field ? `${String(field)}: ` : ""}${issue.msg ?? "valor inválido"}`;
        })
        .join(" ");
    }
  }

  const defaults: Record<number, string> = {
    401: "Sua sessão expirou. Entre novamente.",
    403: "Você não tem permissão para realizar esta ação.",
    404: "O recurso solicitado não foi encontrado.",
    409: "Esta ação conflita com o estado atual.",
    422: "Revise os dados informados.",
  };
  return defaults[status] ?? "Não foi possível concluir a solicitação.";
}

export async function apiRequest<T>(
  path: string,
  options: RequestInit = {},
  authenticated = true,
): Promise<T> {
  const headers = new Headers(options.headers);
  const token = getAccessToken();

  if (authenticated && token) headers.set("Authorization", `Bearer ${token}`);
  if (options.body && !(options.body instanceof FormData)) {
    headers.set("Content-Type", headers.get("Content-Type") ?? "application/json");
  }

  let response: Response;
  try {
    response = await fetch(`${API_URL}${path}`, { ...options, headers });
  } catch {
    throw new ApiError(
      0,
      "Não foi possível acessar o servidor. Confira se o backend está em execução.",
    );
  }

  if (response.status === 204) return undefined as T;

  const payload: unknown = await response.json().catch(() => null);
  if (!response.ok) {
    if (authenticated && response.status === 401) {
      clearAccessToken();
      window.dispatchEvent(new Event("guildbox:unauthorized"));
    }
    throw new ApiError(response.status, errorMessage(payload, response.status));
  }

  return payload as T;
}

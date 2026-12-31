import type {
  CreateInvestigationInput,
  HealthResponse,
  Investigation,
  InvestigationEvent,
  ModuleInfo,
  Report,
} from "@/types/api";

const API_BASE = import.meta.env.VITE_API_BASE_URL ?? "/api/v1";

export class ApiError extends Error {
  status: number;
  constructor(message: string, status: number) {
    super(message);
    this.name = "ApiError";
    this.status = status;
  }
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(`${API_BASE}${path}`, {
    ...init,
    headers: {
      "Content-Type": "application/json",
      ...(init?.headers ?? {}),
    },
  });
  if (!response.ok) {
    let message = `Request failed (${response.status})`;
    try {
      const data = await response.json();
      if (typeof data?.detail === "string") message = data.detail;
      else if (Array.isArray(data?.detail)) {
        message = data.detail.map((d: { msg?: string }) => d.msg ?? "Invalid value").join("; ");
      }
    } catch {
      // ignore parse errors
    }
    throw new ApiError(message, response.status);
  }
  return (await response.json()) as T;
}

export const api = {
  health: () => request<HealthResponse>("/health"),
  listModules: () => request<{ items: ModuleInfo[] }>("/modules").then((r) => r.items),
  listInvestigations: () =>
    request<{ items: Investigation[] }>("/investigations").then((r) => r.items),
  getInvestigation: (id: string) => request<Investigation>(`/investigations/${id}`),
  getResults: (id: string) => request<Report>(`/investigations/${id}/results`),
  getEvents: (id: string) =>
    request<{ items: InvestigationEvent[] }>(`/investigations/${id}/events`).then((r) => r.items),
  createInvestigation: (payload: CreateInvestigationInput) =>
    request<Investigation>("/investigations", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  cancelInvestigation: (id: string) =>
    request<Investigation>(`/investigations/${id}/cancel`, { method: "POST" }),
  refreshInvestigation: (id: string, modules: string[] = []) =>
    request<Investigation>(`/investigations/${id}/refresh`, {
      method: "POST",
      body: JSON.stringify({ modules }),
    }),
};
